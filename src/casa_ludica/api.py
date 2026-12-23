"""A small JSON API to read and feed the catalog from scripts (D83).

It needs the key the admin creates under "API keys", sent as "Authorization: Bearer <key>".
Games can be created from scratch or from a BGDB id; fields given in the request win over
BGDB's. Levels are 0 to 5 in steps of 0.5; null removes one. Tags can be renamed, merged
and deleted as in Admin -> Tags, and features given their tags (D111). Games can be lent and
plays recorded; covers are read and replaced here too (D112). Places where games are kept
are listed and changed here, and a game's place is part of the game (D114).
"""

import datetime
import hmac
import io
import sqlite3
from contextlib import closing
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from casa_ludica import (
    admin,
    bgdb,
    bgg,
    bgg_data,
    db,
    games,
    history,
    importer,
    loans,
    locations,
    players,
    profiles,
    traits_admin,
)
from casa_ludica.covers import CoverError, delete_cover, save_cover
from casa_ludica.hidden_text import strip_hidden
from casa_ludica.security import RateLimiter, hash_token
from casa_ludica.web import MAX_UPLOAD, Database

MAX_TAGS = 40
MAX_BODY = 64 * 1024  # bytes; a game with long descriptions in both languages fits easily
MAX_COVER = MAX_UPLOAD  # a photo, as in the game form
COVER_TYPES = {"image/jpeg", "image/png", "image/webp"}
FIRST_PLAY = datetime.date(1900, 1, 1)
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
    # The name of a place from /api/v1/locations; null or "": no place (D114)
    location: str | None = Field(None, max_length=200)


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
    loan = database.execute(
        "SELECT profiles.name, lent_on FROM loans JOIN profiles ON profiles.id = profile_id"
        " WHERE game_id = ? AND returned_on IS NULL",
        (game_id,),
    ).fetchone()
    stats = history.game_stats(database, game_id)
    place = locations.find(database, game["location_id"]) if game["location_id"] else None
    return {
        **{field: game[field] for field in fields},
        "bgg": {"id": link.bgg_id, "name": link.game.name} if link else None,
        "has_cover": bool(game["cover"]),
        "has_bgg_cover": bool(link and link.cover),
        "lent_to": {"name": loan["name"], "since": loan["lent_on"]} if loan else None,
        "plays": stats["plays"],
        "last_played": stats["last"],
        "location": place["name"] if place else None,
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


TAG_ROWS = (
    "SELECT id, name, kind, (SELECT count(*) FROM game_tags WHERE tag_id = tags.id) AS games,"
    " (SELECT group_concat(slug) FROM feature_tags JOIN traits ON traits.id = trait_id"
    "  WHERE tag_id = tags.id) AS features FROM tags"
)


def _tag_json(row: sqlite3.Row) -> dict[str, Any]:
    features = sorted(row["features"].split(",")) if row["features"] else []
    return {**{key: row[key] for key in ("id", "name", "kind", "games")}, "features": features}


@router.get("/tags")
def tags(database: Database) -> list[dict[str, Any]]:
    """Every tag, spelled as on BGG, with how many games have it and the features it counts
    toward."""
    rows = database.execute(f"{TAG_ROWS} ORDER BY name COLLATE NOCASE")  # noqa: S608
    return [_tag_json(row) for row in rows]


class TagChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)


@router.patch("/tags/{tag_id}")
def rename_tag(database: Database, tag_id: admin.RowId, change: TagChange) -> dict[str, Any]:
    """Renames a tag; the name of another tag merges the two into that one (D111)."""
    names = admin._tag_names(change.name)  # noqa: SLF001
    if not names or len(names) != 1:
        raise HTTPException(422, "One printable name of at most 60 characters is needed")
    result = traits_admin.rename_or_merge(database, tag_id, names[0])
    if result is None:
        raise HTTPException(404, "No such tag")
    row = database.execute(f"{TAG_ROWS} WHERE id = ?", (result,)).fetchone()  # noqa: S608
    return {**_tag_json(row), "merged": result != tag_id}


@router.delete("/tags/{tag_id}")
def delete_tag(database: Database, tag_id: admin.RowId) -> dict[str, Any]:
    """Deletes a tag and takes it off its games. Not a tag a feature counts: that is set in
    Admin → Features (D111)."""
    with database:
        database.execute("BEGIN IMMEDIATE")
        row = database.execute(f"{TAG_ROWS} WHERE id = ?", (tag_id,)).fetchone()  # noqa: S608
        if not row:
            raise HTTPException(404, "No such tag")
        if row["features"]:
            raise HTTPException(
                409, f"Features count this tag ({row['features']}); change them in Admin first"
            )
        database.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
    return {"deleted": row["name"], "games": row["games"]}


# Places where games are kept (D114)


class LocationName(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)


def _location_name(name: str) -> str:
    cleaned = locations.clean(name)
    if cleaned is None:
        raise HTTPException(
            422, f"A location needs 1 to {locations.LONGEST} characters that can be shown"
        )
    return cleaned


def _location_json(row: sqlite3.Row) -> dict[str, Any]:
    return {key: row[key] for key in ("id", "name", "games")}


@router.get("/locations")
def list_locations(database: Database) -> list[dict[str, Any]]:
    """Every place, alphabetically, with how many games are there."""
    return [_location_json(row) for row in locations.all_locations(database)]


@router.post("/locations", status_code=201)
def add_location(database: Database, body: LocationName) -> dict[str, Any]:
    location_id = locations.add(database, _location_name(body.name))
    if location_id is None:
        raise HTTPException(409, "A location with this name exists already")
    return _location_json(locations.find(database, location_id))


@router.patch("/locations/{location_id}")
def rename_location(
    database: Database, location_id: admin.RowId, body: LocationName
) -> dict[str, Any]:
    result = locations.rename(database, location_id, _location_name(body.name))
    if result is None:
        raise HTTPException(404, "No such location")
    if not result:
        raise HTTPException(409, "Another location has this name")
    return _location_json(locations.find(database, location_id))


@router.delete("/locations/{location_id}")
def delete_location(database: Database, location_id: admin.RowId) -> dict[str, Any]:
    """Deletes a place; its games keep no place."""
    with database:
        database.execute("BEGIN IMMEDIATE")
        row = locations.find(database, location_id)
        if not row:
            raise HTTPException(404, "No such location")
        database.execute("DELETE FROM locations WHERE id = ?", (location_id,))
    return {"deleted": row["name"], "games": row["games"]}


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
    given = body.model_dump(exclude_unset=True, exclude={"levels", "tags", "bgdb_id", "location"})
    values = start | given
    title = " ".join(strip_hidden(str(values.get("title") or "")).split())  # D116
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
    # By name, not id: a save in parallel may remove a tag nobody else has (D113) before this
    # one takes the lock; save_game then makes it again instead of leaving it off
    by_id = {tag["id"]: tag["name"] for tag in games.all_tags(database)}
    new_tags = (*dict.fromkeys(by_id[i] for i in tag_ids if i in by_id), *new_tags)
    tag_ids = set()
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
        if "location" in body.model_fields_set:
            # A blank name means no place, like null
            wanted = (body.location or "").strip() or None
            place = locations.by_name(database, wanted) if wanted else None
            if wanted is not None and place is None:
                raise HTTPException(422, "Unknown location; see /api/v1/locations")
            row["location_id"] = place["id"] if place else None
        game_id = games.save_game(
            database, game_id, row, strengths, tag_ids, new_tags, category_tags=categories
        )
        database.executemany(
            "DELETE FROM game_traits WHERE game_id = ? AND trait_id = ?",
            [(game_id, trait_id) for trait_id in removed],
        )
    return _game_json(database, game_id)


# Features and their tags (D111)


class FeatureTags(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Names unknown so far become new tags, as in Admin -> Features
    tags: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(max_length=MAX_TAGS)
    main_tag: str | None = None


def _tag_id(database: sqlite3.Connection, name: str) -> int | None:
    # Names are unique whatever the case of A to Z (COLLATE NOCASE)
    row = database.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
    return row["id"] if row else None


@router.put("/features/{slug}/tags")
def set_feature_tags(database: Database, slug: str, body: FeatureTags) -> dict[str, Any]:
    """Which tags give a game this feature, and the main one, set when nothing more specific
    fits. Replaces the feature's tags."""
    trait = database.execute(
        "SELECT id FROM traits WHERE slug = ? AND kind = 'feature'", (slug,)
    ).fetchone()
    if not trait:
        raise HTTPException(404, "No such feature")
    # Cleaned like a game's tags: spaces folded, one name each (a line break is a space)
    names = list(dict.fromkeys(" ".join(name.split()) for name in body.tags))
    main = " ".join((body.main_tag or "").split())
    if not all(names) or not all(name.isprintable() for name in [*names, main]):
        raise HTTPException(422, "Tag names are printable and at most 60 characters long")
    with database:
        database.execute("BEGIN IMMEDIATE")
        database.executemany(
            "INSERT INTO tags (name, kind) VALUES (?, 'mechanic') ON CONFLICT (name) DO NOTHING",
            [(name,) for name in names],
        )
        ids = {_tag_id(database, name) for name in names}
        # Looked up the way the tags are stored, so the database decides what counts as the same
        main_id = _tag_id(database, main) if main else None
        if main and main_id not in ids:
            raise HTTPException(422, "The main tag must be one of the tags")
        traits_admin.set_feature_tags(database, trait["id"], ids, main_id)
    return next(feature for feature in features(database) if feature["slug"] == slug)


# Lending (D102, D112)


def _profile_by_name(database: sqlite3.Connection, name: str) -> int:
    # Spelled as when the profile was made: spaces, case and Unicode forms don't matter
    cleaned = profiles.clean_name(name)
    row = (
        cleaned
        and database.execute(
            "SELECT id FROM profiles WHERE name_key = ?", (profiles.name_key(cleaned),)
        ).fetchone()
    )
    if not row:
        raise HTTPException(422, f"No profile is called {name!r}")
    return row["id"]


# Profiles (D124)


def _profile_json(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "name": row["name"],
        "guest": bool(row["is_guest"]),
        "birth_date": row["birth_date"],
        "age": players.age(row["birth_date"]),
    }


@router.get("/profiles")
def list_profiles(database: Database) -> list[dict[str, Any]]:
    """Every profile with its date of birth and age, if given."""
    rows = database.execute("SELECT * FROM profiles ORDER BY name_key").fetchall()
    return [_profile_json(row) for row in rows]


CHOICE_WORDS = {2: "must", 1: "like", 0: "dont_care", -1: "no_thanks"}  # (D105, D130)


@router.get("/profiles/{name}")
def get_profile(database: Database, name: str) -> dict[str, Any]:
    """One profile with its answers, as on its Me page (D131): every feature's choice, every
    level wanted (null for don't care) and the length (null for any)."""
    try:
        profile_id = _profile_by_name(database, name)
    except HTTPException:
        raise HTTPException(404, f"No profile is called {name!r}") from None
    row = database.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    traits, levels = profiles.answers(database, profile_id)
    return _profile_json(row) | {
        "preferences": {
            "features": {trait["slug"]: CHOICE_WORDS[trait["choice"]] for trait in traits},
            "levels": {level["slug"]: level["level"] for level in levels},
            "minutes": row["preferred_minutes"],
        }
    }


class ProfileChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    birth_date: str | None = Field(default=None, max_length=10)  # 2015-12-18, null removes it


@router.patch("/profiles/{name}")
def change_profile(database: Database, name: str, change: ProfileChange) -> dict[str, Any]:
    """Changes only the fields given; the profile is named as in the app."""
    profile_id = _profile_by_name(database, name)
    if "birth_date" in change.model_fields_set:
        try:
            born = profiles.clean_birth_date(change.birth_date or "")
        except ValueError:
            raise HTTPException(
                422, "birth_date: a date from 1900 to today, like 2015-12-18"
            ) from None
        with database:
            profiles.save_birth_date(database, profile_id, born)
    row = database.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    return _profile_json(row)


def _existing_game(database: sqlite3.Connection, game_id: int) -> None:
    if not games.find_game(database, game_id):
        raise HTTPException(404, "No such game")


@router.get("/loans")
def current_loans(database: Database) -> list[dict[str, Any]]:
    """The games that are away and who has them, longest away first."""
    return [
        {
            "game_id": row["game_id"],
            "title": row["title"],
            "name": row["name"],
            "since": row["lent_on"],
        }
        for row in database.execute(
            "SELECT game_id, games.title, profiles.name, lent_on FROM loans"
            " JOIN games ON games.id = game_id JOIN profiles ON profiles.id = profile_id"
            " WHERE returned_on IS NULL ORDER BY lent_on, loans.id"
        )
    ]


class Loan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)  # the borrower's profile


@router.post("/games/{game_id}/loan", status_code=201)
def lend_game(database: Database, game_id: admin.RowId, body: Loan) -> dict[str, Any]:
    """Lends the game to someone with a profile; it stays out of suggestions until it's back."""
    _existing_game(database, game_id)
    if not loans.lend(database, game_id, _profile_by_name(database, body.name)):
        raise HTTPException(409, "The game is lent already")
    return _game_json(database, game_id)


@router.delete("/games/{game_id}/loan")
def return_game(database: Database, game_id: admin.RowId) -> dict[str, Any]:
    """The game is back. Nothing changes if it wasn't away."""
    _existing_game(database, game_id)
    loans.give_back(database, game_id)
    return _game_json(database, game_id)


# Plays (D59, D112)


def _play_json(database: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    players = database.execute(
        "SELECT profiles.name, stars FROM play_players JOIN profiles ON profiles.id = profile_id"
        " WHERE play_id = ? ORDER BY profiles.name_key",
        (row["id"],),
    ).fetchall()
    stars = [player["stars"] for player in players if player["stars"]]
    return {
        "id": row["id"],
        "game_id": row["game_id"],
        "title": row["title"],
        "played_on": row["played_on"],
        "players": [player["name"] for player in players],
        "stars": round(sum(stars) / len(stars), 1) if stars else None,
    }


@router.get("/plays")
def list_plays(
    database: Database,
    game_id: Annotated[int | None, Query(ge=1, lt=2**63)] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> list[dict[str, Any]]:
    """What was played when and by whom, newest first; with game_id, only that game."""
    rows = database.execute(
        "SELECT plays.id, game_id, games.title, played_on FROM plays"
        " JOIN games ON games.id = game_id WHERE ? IS NULL OR game_id = ?"
        " ORDER BY played_on DESC, plays.id DESC LIMIT ?",
        (game_id, game_id, limit),
    ).fetchall()
    return [_play_json(database, row) for row in rows]


class NewPlay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    game_id: int = Field(ge=1, lt=2**63)
    players: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(
        min_length=1, max_length=50
    )
    played_on: datetime.date | None = None  # today if left out


@router.post("/plays", status_code=201)
def record_play(database: Database, body: NewPlay) -> dict[str, Any]:
    """Records a play, as "We're playing it" in a lobby does. Players need a profile."""
    _existing_game(database, body.game_id)
    # The server's day: a play "today" in a time zone ahead of it may wait until midnight here
    if body.played_on and not FIRST_PLAY <= body.played_on <= datetime.date.today():
        raise HTTPException(422, "A play can't be in the future or before 1900")
    with database:
        database.execute("BEGIN IMMEDIATE")  # the players can't go away meanwhile
        ids = list(dict.fromkeys(_profile_by_name(database, name) for name in body.players))
        play_id = history.log_play(database, body.game_id, ids, body.played_on)
    row = database.execute(
        "SELECT plays.id, game_id, games.title, played_on FROM plays"
        " JOIN games ON games.id = game_id WHERE plays.id = ?",
        (play_id,),
    ).fetchone()
    return _play_json(database, row)


# Covers (D112)


@router.get("/games/{game_id}/cover")
def get_cover(
    request: Request,
    database: Database,
    game_id: admin.RowId,
    source: Annotated[str, Query(pattern="^(own|bgg)$")] = "",
) -> FileResponse:
    """The game's cover as stored here: its own photo, or BGG's cover kept when the game was
    linked. Without source, the one the game's page shows (its own first). BGG isn't asked."""
    game = games.find_game(database, game_id)
    if not game:
        raise HTTPException(404, "No such game")
    bgg_row = database.execute("SELECT cover FROM bgg_games WHERE game_id = ?", (game_id,))
    bgg_cover = (bgg_row.fetchone() or {"cover": None})["cover"]
    own = game["cover"] if source in ("", "own") else None
    stored = own or (bgg_cover if source in ("", "bgg") else None)
    path = request.app.state.covers / stored if stored else None
    if not path or not path.is_file():
        raise HTTPException(404, "The game has no such cover")
    # Own photos are JPEG; BGG's keep their type (JPEG, PNG or WebP), told by the file name
    return FileResponse(path)


@router.put("/games/{game_id}/cover")
async def put_cover(request: Request, game_id: admin.RowId) -> dict[str, Any]:
    """Replaces the game's own photo with the image in the body (JPEG, PNG or WebP, sent as
    such). It is turned upright, scaled down and stored without metadata, as in the form."""
    kind = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if kind not in COVER_TYPES:
        raise HTTPException(415, "Send the image as image/jpeg, image/png or image/webp")
    with closing(db.connect(request.app.state.database)) as database:
        if not games.find_game(database, game_id):  # before the work on the picture
            raise HTTPException(404, "No such game")
    picture = await request.body()
    covers_dir = request.app.state.covers
    try:
        name = await run_in_threadpool(save_cover, io.BytesIO(picture), covers_dir)
    except CoverError as error:
        raise HTTPException(422, "Not a usable image") from error
    return await run_in_threadpool(_store_cover, request, game_id, name)


def _store_cover(request: Request, game_id: int, name: str | None) -> dict[str, Any]:
    covers_dir = request.app.state.covers
    with closing(db.connect(request.app.state.database)) as database:
        try:
            with database:
                database.execute("BEGIN IMMEDIATE")
                old = database.execute(
                    "SELECT cover FROM games WHERE id = ?", (game_id,)
                ).fetchone()
                if old:
                    database.execute("UPDATE games SET cover = ? WHERE id = ?", (name, game_id))
        except BaseException:
            delete_cover(name, covers_dir)  # the new photo isn't used
            raise
        if old is None:
            delete_cover(name, covers_dir)
            raise HTTPException(404, "No such game")
        delete_cover(old["cover"], covers_dir)
        return _game_json(database, game_id)


@router.delete("/games/{game_id}/cover")
def delete_own_cover(request: Request, game_id: admin.RowId) -> dict[str, Any]:
    """Removes the game's own photo; a BGG cover, if any, shows again."""
    return _store_cover(request, game_id, None)
