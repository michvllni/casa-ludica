"""A small JSON API to read and feed the catalog from scripts (D83).

It needs the key the admin creates under "API keys", sent as "Authorization: Bearer <key>".
Games can be created from scratch or from a BGDB id; fields given in the request win over
BGDB's. Levels are 0 to 5 in steps of 0.5; null removes one.
"""

import hmac
import sqlite3
from contextlib import closing
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from casa_ludica import admin, bgdb, bgg, bgg_data, db, games, importer
from casa_ludica.security import RateLimiter, hash_token
from casa_ludica.web import Database

MAX_TAGS = 40
MAX_BODY = 64 * 1024  # bytes; a game with long descriptions in both languages fits easily
ALREADY_THERE = "This BGDB game is in the collection already"


def key_hash(database: sqlite3.Connection) -> str | None:
    row = database.execute("SELECT key_hash FROM api_access").fetchone()
    return row["key_hash"] if row else None


def _require_key(request: Request, authorization: Annotated[str, Header()] = "") -> None:
    scheme, _, key = authorization.partition(" ")
    with closing(db.connect(request.app.state.database)) as database:
        stored = key_hash(database)
    usable = stored and scheme.casefold() == "bearer" and key
    if usable and hmac.compare_digest(hash_token(key.strip()), stored):
        return
    # Only failed attempts count, so guessing is slow but a working script is never held up
    limiter: RateLimiter = request.app.state.api_limiter
    if not limiter.try_acquire(request.client.host if request.client else None):
        raise HTTPException(429, "Too many attempts with a wrong key")
    raise HTTPException(401, "A valid API key is needed", headers={"WWW-Authenticate": "Bearer"})


router = APIRouter(prefix="/api/v1", dependencies=[Depends(_require_key)])


class GameFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(None, min_length=1, max_length=120)
    min_players: int | None = Field(None, ge=1, le=99)
    max_players: int | None = Field(None, ge=1, le=99)
    min_minutes: int | None = Field(None, ge=1, le=1440)
    max_minutes: int | None = Field(None, ge=1, le=1440)
    min_age: int | None = Field(None, ge=0, le=99)
    description_de: str | None = Field(None, max_length=5000)
    description_en: str | None = Field(None, max_length=5000)
    base_game_id: int | None = Field(None, ge=1)
    # Level slug -> 0 to 5 in steps of 0.5; null removes the level from the game
    levels: dict[str, float | None] | None = None
    # Replaces the game's tags; names unknown so far become new tags
    tags: list[Annotated[str, Field(min_length=1, max_length=60)]] | None = Field(
        None, max_length=MAX_TAGS
    )


class NewGame(GameFields):
    bgdb_id: str | None = None


def _game_json(database: sqlite3.Connection, game_id: int) -> dict[str, Any]:
    game = games.find_game(database, game_id)
    if not game:
        raise HTTPException(404, "No such game")
    levels = {
        row["slug"]: row["strength"]
        for row in database.execute(
            "SELECT slug, strength FROM game_traits JOIN traits ON traits.id = trait_id"
            " WHERE game_id = ? AND kind = 'level' ORDER BY traits.position",
            (game_id,),
        )
    }
    tags = [
        row["name"]
        for row in database.execute(
            "SELECT name FROM tags JOIN game_tags ON tags.id = tag_id WHERE game_id = ?"
            " ORDER BY name",
            (game_id,),
        )
    ]
    fields = (
        "id",
        "title",
        "min_players",
        "max_players",
        "min_minutes",
        "max_minutes",
        "min_age",
        "description_de",
        "description_en",
        "base_game_id",
        "bgdb_id",
    )
    link = bgg_data.linked(database, game_id)
    return {
        **{field: game[field] for field in fields},
        "bgg": {"id": link.bgg_id, "name": link.game.name} if link else None,
        "has_cover": bool(game["cover"]),
        "levels": levels,
        "tags": tags,
        "page": f"/games/{game_id}",
    }


@router.get("/levels")
def levels(database: Database) -> list[dict[str, Any]]:
    """The levels a game can have, with what they mean."""
    return [
        {
            "slug": row["slug"],
            "name_de": row["name_de"],
            "name_en": row["name_en"],
            "description_en": row["description_en"],
        }
        for row in database.execute("SELECT * FROM traits WHERE kind = 'level' ORDER BY position")
    ]


@router.get("/features")
def features(database: Database) -> list[dict[str, Any]]:
    """What players like or refuse, and the tags that give a game each of them.

    A game has a feature when it has any of its tags; "main_tag" is the one to set when no
    more specific tag fits.
    """
    groups, _ = games.tag_groups(database)
    primary = {
        (row["trait_id"], row["tag_id"])
        for row in database.execute("SELECT trait_id, tag_id FROM feature_tags WHERE is_primary")
    }
    return [
        {
            "slug": trait["slug"],
            "name_de": trait["name_de"],
            "name_en": trait["name_en"],
            "description_en": trait["description_en"],
            "tags": [tag["name"] for tag in tags],
            "main_tag": next(
                (tag["name"] for tag in tags if (trait["id"], tag["id"]) in primary), None
            ),
        }
        for trait, tags in groups
    ]


@router.get("/tags")
def tags(database: Database) -> list[dict[str, Any]]:
    """Every tag, spelled as on BGG, with how many games have it."""
    return [
        {"name": row["name"], "kind": row["kind"], "games": row["games"]}
        for row in database.execute(
            "SELECT name, kind, count(game_id) AS games FROM tags"
            " LEFT JOIN game_tags ON tags.id = tag_id GROUP BY tags.id ORDER BY name COLLATE NOCASE"
        )
    ]


@router.get("/games")
def list_games(database: Database) -> list[dict[str, Any]]:
    return [_game_json(database, row["id"]) for row in games.all_games(database)]


@router.get("/games/{game_id}")
def get_game(database: Database, game_id: admin.RowId) -> dict[str, Any]:
    return _game_json(database, game_id)


@router.get("/bgdb/search")
def search_bgdb(request: Request, database: Database, q: str) -> list[dict[str, Any]]:
    """Games on BGDB by title, and which of them are in the collection already."""
    try:
        hits = request.app.state.bgdb.search(q[:100], importer.LANGUAGE)
    except bgdb.BgdbError as error:
        raise HTTPException(502, f"BGDB: {error.kind}") from error
    owned = importer.collection_ids(database)
    return [
        {
            "bgdb_id": hit.id,
            "name": hit.name,
            "year": hit.year,
            "expansion": hit.expansion,
            "game_id": owned.get(hit.id),
        }
        for hit in hits
    ]


class BggLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bgg_id: int = Field(ge=1, lt=10**9)


def _bgg(request: Request) -> bgg.Client:
    client: bgg.Client = request.app.state.bgg
    if not client.enabled:
        raise HTTPException(503, "BGG has no key on this server")
    return client


def _bgg_failed(error: bgg.BggError) -> HTTPException:
    if error.kind == "taken":
        return HTTPException(409, "Another game is linked to this BGG game")
    if error.kind == "not_found":
        return HTTPException(404, "BGG doesn't know this game")
    if error.kind == "busy":  # BGG prepares the answer; asking again shortly works
        return HTTPException(503, "BGG: busy, try again shortly", headers={"Retry-After": "10"})
    headers = {"Retry-After": str(error.wait_seconds)} if error.wait_seconds else None
    status = 429 if error.kind == "limit" else 502
    return HTTPException(status, f"BGG: {error.kind}", headers=headers)


@router.get("/bgg/search")
def search_bgg(
    request: Request, database: Database, q: str, page: Annotated[int, Query(ge=1, le=100)] = 1
) -> list[dict[str, Any]]:
    """Games on BGG by title, 30 a page, and which of them are linked to a game in the
    collection; a title in quotes finds that exact name. Through the server's BGG client, so
    BGG's rules hold: spaced out, results kept (D79, D98)."""
    try:
        hits = _bgg(request).search(q[:100])[(page - 1) * 30 : page * 30]
    except bgg.BggError as error:
        raise _bgg_failed(error) from error
    return [
        {
            "bgg_id": hit.id,
            "name": hit.name,
            "year": hit.year,
            "expansion": hit.expansion,
            "game_id": bgg_data.owner(database, hit.id),
        }
        for hit in hits
    ]


@router.post("/games/{game_id}/bgg")
def link_bgg(
    request: Request, database: Database, game_id: admin.RowId, body: BggLink
) -> dict[str, Any]:
    """Links the game to a BGG game like the game form does: BGG's data and covers, stored
    apart from our own fields (D79). Linking again refreshes the data."""
    client = _bgg(request)
    if not games.find_game(database, game_id):
        raise HTTPException(404, "No such game")
    other = bgg_data.owner(database, body.bgg_id)
    if other is not None and other != game_id:  # refused before asking BGG, like the form
        raise _bgg_failed(bgg.BggError("taken"))
    try:
        bgg_data.link(database, request.app.state.covers, client, game_id, body.bgg_id)
    except bgg.BggError as error:
        raise _bgg_failed(error) from error
    return _game_json(database, game_id)


@router.delete("/games/{game_id}/bgg")
def unlink_bgg(request: Request, database: Database, game_id: admin.RowId) -> dict[str, Any]:
    if not games.find_game(database, game_id):
        raise HTTPException(404, "No such game")
    bgg_data.unlink(database, request.app.state.covers, game_id)
    return _game_json(database, game_id)


@router.post("/games", status_code=201)
def create_game(request: Request, database: Database, body: NewGame) -> dict[str, Any]:
    start: dict[str, Any] = {"min_age": 0, "description_de": "", "description_en": ""}
    strengths: dict[int, float] = {}
    tag_ids: set[int] = set()
    new_tags: tuple[str, ...] = ()
    categories: set[str] = set()
    if body.bgdb_id:
        if not bgdb.GAME_ID.fullmatch(body.bgdb_id):
            raise HTTPException(422, "bgdb_id is not a BGDB id")
        if body.bgdb_id in importer.collection_ids(database):
            raise HTTPException(409, ALREADY_THERE)
        try:
            found = request.app.state.bgdb.game(body.bgdb_id, importer.LANGUAGE)
        except bgdb.BgdbError as error:
            if error.kind == "not_found":
                raise HTTPException(404, "BGDB doesn't know this game") from error
            raise HTTPException(502, f"BGDB: {error.kind}") from error
        imported = importer.from_bgdb(database, found)
        start |= {k: v for k, v in imported.values.items() if v != ""}
        strengths, tag_ids = imported.strengths, imported.chosen_tags
        new_tags, categories = tuple(imported.new_tags), set(imported.category_tags)
    return _save(database, None, start, body, strengths, tag_ids, new_tags, categories)


@router.patch("/games/{game_id}")
def update_game(database: Database, game_id: admin.RowId, body: GameFields) -> dict[str, Any]:
    game = games.find_game(database, game_id)
    if not game:
        raise HTTPException(404, "No such game")
    current = {key: game[key] for key in game.keys()}  # noqa: SIM118
    return _save(
        database,
        game_id,
        current,
        body,
        games.strengths(database, game_id),
        games.tags_of(database, game_id),
        (),
        set(),
    )


def _save(
    database: sqlite3.Connection,
    game_id: int | None,
    start: dict[str, Any],
    body: GameFields,
    strengths: dict[int, float],
    tag_ids: set[int],
    new_tags: tuple[str, ...],
    categories: set[str],
) -> dict[str, Any]:
    given = body.model_dump(exclude_unset=True, exclude={"levels", "tags", "bgdb_id"})
    values = start | given
    title = " ".join(str(values.get("title") or "").split())
    if not title or not title.isprintable():
        raise HTTPException(422, "title is missing or has characters that can't be shown")
    numbers = {}
    for field in admin.NUMBER_FIELDS:
        value = values.get(field)
        if value in (None, ""):
            raise HTTPException(422, f"{field} is missing")
        numbers[field] = int(value)
    if numbers["min_players"] > numbers["max_players"]:
        raise HTTPException(422, "min_players is more than max_players")
    if numbers["min_minutes"] > numbers["max_minutes"]:
        raise HTTPException(422, "min_minutes is more than max_minutes")

    removed: set[int] = set()
    strengths = dict(strengths)
    if body.levels:
        known = {
            row["slug"]: row["id"]
            for row in database.execute("SELECT id, slug FROM traits WHERE kind = 'level'")
        }
        for slug, value in body.levels.items():
            if slug not in known:
                raise HTTPException(422, f"Unknown level {slug!r}; see /api/v1/levels")
            if value is None:
                strengths.pop(known[slug], None)
                removed.add(known[slug])
            elif 0 <= value <= 5 and value * 2 == int(value * 2):
                strengths[known[slug]] = float(value)
            else:
                raise HTTPException(422, f"Level {slug!r} must be 0 to 5 in steps of 0.5")
    if body.tags is not None:
        names = list(dict.fromkeys(" ".join(name.split()) for name in body.tags))
        if not all(name and name.isprintable() for name in names):
            raise HTTPException(422, "A tag name is empty or has characters that can't be shown")
        existing = {tag["name"].casefold(): tag["id"] for tag in games.all_tags(database)}
        tag_ids = {existing[n.casefold()] for n in names if n.casefold() in existing}
        new_tags = tuple(n for n in names if n.casefold() not in existing)
        categories = set()

    row = {
        "title": title,
        **numbers,
        # Cleaned like the admin form does
        "description_de": (values.get("description_de") or "").strip().replace("\r\n", "\n"),
        "description_en": (values.get("description_en") or "").strip().replace("\r\n", "\n"),
    }
    if game_id is None:
        row |= {
            "bgdb_id": values.get("bgdb_id") or None,
            "bgdb_slug": values.get("bgdb_slug") or None,
        }
    with database:
        database.execute("BEGIN IMMEDIATE")
        if game_id is not None and not games.find_game(database, game_id):
            raise HTTPException(404, "No such game")
        # Looked at again under the lock: a parallel request may have imported it meanwhile
        if game_id is None and row["bgdb_id"] in importer.collection_ids(database):
            raise HTTPException(409, ALREADY_THERE)
        base = values.get("base_game_id")
        allowed = {b["id"] for b in admin._possible_bases(database, game_id)}  # noqa: SLF001
        if base not in (None, "") and int(base) not in allowed:
            raise HTTPException(422, "base_game_id can't be this game's base game")
        row["base_game_id"] = int(base) if base not in (None, "") else None
        game_id = games.save_game(
            database, game_id, row, strengths, tag_ids, new_tags, category_tags=categories
        )
        database.executemany(
            "DELETE FROM game_traits WHERE game_id = ? AND trait_id = ?",
            [(game_id, trait_id) for trait_id in removed],
        )
    return _game_json(database, game_id)
