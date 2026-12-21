"""The game catalog: queries and the public pages."""

import sqlite3
import unicodedata
import urllib.parse
from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, Path, Query, Request, Response
from starlette.datastructures import QueryParams

from casa_ludica import bgg_data, history, loans, locations, players, ranking
from casa_ludica.hidden_text import strip_hidden
from casa_ludica.web import (
    CurrentProfile,
    Database,
    IsAdmin,
    query_number,
    redirect,
    render,
    set_cookie,
)

router = APIRouter()


class GameGoneError(Exception):
    """The game was deleted in the meantime."""


class InvalidBaseError(Exception):
    """The chosen base game is missing or is an expansion itself."""


def _sort_key(title: str) -> str:
    """Sorts "Ökolopoly" next to "Ohanami" instead of after "Z"."""
    letters = unicodedata.normalize("NFKD", title.casefold())
    return "".join(letter for letter in letters if not unicodedata.combining(letter))


def all_games(database: sqlite3.Connection) -> list[sqlite3.Row]:
    rows = database.execute("SELECT * FROM games").fetchall()
    return sorted(rows, key=lambda row: (_sort_key(row["title"]), row["id"]))


def all_traits(database: sqlite3.Connection) -> list[sqlite3.Row]:
    return database.execute("SELECT * FROM traits ORDER BY position, id").fetchall()


def all_tags(database: sqlite3.Connection) -> list[sqlite3.Row]:
    return database.execute("SELECT * FROM tags ORDER BY name COLLATE NOCASE").fetchall()


def tag_groups(
    database: sqlite3.Connection,
) -> tuple[list[tuple[sqlite3.Row, list[sqlite3.Row]]], list[sqlite3.Row]]:
    """Tags under the features they count for, and the tags that count for none."""
    tags = all_tags(database)
    links = database.execute("SELECT trait_id, tag_id FROM feature_tags").fetchall()
    pairs = {(row["trait_id"], row["tag_id"]) for row in links}
    groups = [
        (trait, [tag for tag in tags if (trait["id"], tag["id"]) in pairs])
        for trait in all_traits(database)
        if trait["kind"] == "feature"
    ]
    linked = {row["tag_id"] for row in links}
    return groups, [tag for tag in tags if tag["id"] not in linked]


def tags_of(database: sqlite3.Connection, game_id: int) -> set[int]:
    rows = database.execute("SELECT tag_id FROM game_tags WHERE game_id = ?", (game_id,))
    return {row["tag_id"] for row in rows}


def find_game(database: sqlite3.Connection, game_id: int) -> sqlite3.Row | None:
    return database.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()


def expansions(database: sqlite3.Connection, game_id: int) -> list[sqlite3.Row]:
    return [row for row in all_games(database) if row["base_game_id"] == game_id]


def strengths(database: sqlite3.Connection, game_id: int) -> dict[int, float]:
    rows = database.execute(
        "SELECT trait_id, strength FROM game_traits WHERE game_id = ?", (game_id,)
    )
    return dict(tuple(row) for row in rows)


UNUSED_TAGS = (
    "DELETE FROM tags WHERE id NOT IN (SELECT tag_id FROM game_tags)"
    " AND id NOT IN (SELECT tag_id FROM feature_tags)"
)


def drop_unused_tags(database: sqlite3.Connection) -> None:
    """Tags no game has and no feature counts go (D113): an import or an edit that left them
    behind would otherwise fill the tag lists. The caller commits."""
    database.execute(UNUSED_TAGS)


HIDDEN_CHECKED = {"title", "description_de", "description_en"}


def save_game(
    database: sqlite3.Connection,
    game_id: int | None,
    values: dict[str, object],
    trait_strengths: dict[int, float],
    tag_ids: set[int] = frozenset(),
    new_tags: tuple[str, ...] = (),
    category_tags: set[str] = frozenset(),
) -> int:
    """Insert or update a game, its levels and its tags. The caller commits."""
    # No hidden characters in what people read (D116)
    values = {
        key: strip_hidden(value) if key in HIDDEN_CHECKED else value
        for key, value in values.items()
    }
    if game_id is None:
        columns = ", ".join(values)
        marks = ", ".join(f":{column}" for column in values)
        game_id = database.execute(
            f"INSERT INTO games ({columns}) VALUES ({marks})",  # noqa: S608 - fixed column names
            values,
        ).lastrowid
    else:
        changes = ", ".join(f"{column} = :{column}" for column in values)
        database.execute(
            f"UPDATE games SET {changes} WHERE id = :id",  # noqa: S608 - fixed column names
            {**values, "id": game_id},
        )
    database.executemany(
        "INSERT INTO game_traits (game_id, trait_id, strength) VALUES (?, ?, ?)"
        " ON CONFLICT (game_id, trait_id) DO UPDATE SET strength = excluded.strength",
        [(game_id, trait_id, strength) for trait_id, strength in trait_strengths.items()],
    )
    # Tags typed in by the admin; the import fills in whether they are mechanics or categories
    database.executemany(
        "INSERT INTO tags (name, kind) VALUES (?, ?) ON CONFLICT (name) DO NOTHING",
        [(name, "category" if name in category_tags else "mechanic") for name in new_tags],
    )
    database.execute("DELETE FROM game_tags WHERE game_id = ?", (game_id,))
    database.executemany(
        "INSERT OR IGNORE INTO game_tags (game_id, tag_id) SELECT ?, id FROM tags WHERE id = ?",
        [(game_id, tag_id) for tag_id in tag_ids],
    )
    database.executemany(
        "INSERT OR IGNORE INTO game_tags (game_id, tag_id) SELECT ?, id FROM tags WHERE name = ?",
        [(game_id, name) for name in new_tags],
    )
    drop_unused_tags(database)  # after the new ones are on, so only the dropped ones go
    return game_id


def ranking_games(database: sqlite3.Connection, *, with_lent: bool = False) -> list[ranking.Game]:
    """Base games with their levels, features (from tags) and expansions, for ranking.
    Lent games, and expansions that are lent, are left out unless with_lent (D102)."""
    strengths: dict[int, dict[str, float]] = {}
    for row in database.execute(
        "SELECT game_id, slug, strength FROM game_traits JOIN traits ON traits.id = trait_id"
        " WHERE kind = 'level'"
    ):
        strengths.setdefault(row["game_id"], {})[row["slug"]] = row["strength"]
    # A game has a feature when it has any tag that counts for it
    for row in database.execute(
        "SELECT DISTINCT game_id, slug FROM game_tags JOIN feature_tags USING (tag_id)"
        " JOIN traits ON traits.id = trait_id"
    ):
        strengths.setdefault(row["game_id"], {})[row["slug"]] = ranking.FEATURE
    from_bgg = bgg_data.ranking_facts(database)

    def build(row: sqlite3.Row, expansions: tuple[ranking.Game, ...] = ()) -> ranking.Game:
        return ranking.Game(
            id=row["id"],
            title=row["title"],
            min_players=row["min_players"],
            max_players=row["max_players"],
            min_minutes=row["min_minutes"],
            max_minutes=row["max_minutes"],
            min_age=row["min_age"],
            strengths=strengths.get(row["id"], {}),
            expansions=expansions,
            best_players=from_bgg.get(row["id"], (frozenset(), False))[0],
            text_heavy=from_bgg.get(row["id"], (frozenset(), False))[1],
        )

    rows = all_games(database)
    if not with_lent:
        away = loans.lent_games(database)
        rows = [row for row in rows if row["id"] not in away]
    expansions: dict[int, list[ranking.Game]] = {}
    for row in rows:
        if row["base_game_id"]:
            expansions.setdefault(row["base_game_id"], []).append(build(row))
    return [
        build(row, tuple(expansions.get(row["id"], ()))) for row in rows if not row["base_game_id"]
    ]


FILTERS = ("q", "players", "minutes", "age", "complexity", "f")


def _search_texts(database: sqlite3.Connection) -> dict[int, str]:
    """Per base game: its title, its tags and its expansions' titles, ready for searching."""
    texts: dict[int, list[str]] = {}
    for row in database.execute("SELECT id, title, base_game_id FROM games"):
        texts.setdefault(row["base_game_id"] or row["id"], []).append(row["title"])
    for row in database.execute(
        "SELECT coalesce(base_game_id, games.id) AS game, name FROM games"
        " JOIN game_tags ON game_id = games.id JOIN tags ON tags.id = tag_id"
    ):
        texts.setdefault(row["game"], []).append(row["name"])
    return {game: _search_key("\n".join(parts)) for game, parts in texts.items()}


UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def _search_key(text: str) -> str:
    """Both spellings, so "Flügel", "Flugel" and "Fluegel" all find "Flügelschlag"."""
    return _sort_key(text) + "\n" + _sort_key(text.casefold().translate(UMLAUTS))


def search(
    database: sqlite3.Connection,
    query: QueryParams,
    every: list[ranking.Game] | None = None,
) -> dict[str, Any]:
    """Games matching the search words and filters, by title; with what the form needs.
    every: the result of ranking_games, if the caller has it already."""
    rows = {row["id"]: row for row in all_games(database) if not row["base_game_id"]}
    features = [trait for trait in all_traits(database) if trait["kind"] == "feature"]
    wanted = [slug for slug in query.getlist("f") if slug in {t["slug"] for t in features}]
    players = query_number(query.get("players", ""), 1, 99)
    minutes = query_number(query.get("minutes", ""), 5, 1440)
    youngest = query_number(query.get("age", ""), 0, 99)
    complexity = query_number(query.get("complexity", ""), 0, 5, 0.5)
    # Words without letters or digits would match everything or nothing
    words = [
        word for word in _sort_key(query.get("q", "")).split() if any(c.isalnum() for c in word)
    ]

    limits = ranking.Limits(
        players=int(players) if players else 0,
        max_minutes=int(minutes) if minutes else None,
        youngest=int(youngest) if youngest is not None else None,
        max_complexity=complexity,
    )
    texts = _search_texts(database)
    found = []
    for game in every if every is not None else ranking_games(database, with_lent=True):
        if any(word not in texts.get(game.id, "") for word in words):
            continue
        # An expansion's tags count too, since it is played together with the base game
        has = {
            slug for g in (game, *game.expansions) for slug, value in g.strengths.items() if value
        }
        if any(slug not in has for slug in wanted):
            continue
        # Without a player count, only the other limits apply
        fits, expansion = ranking.playable(
            game, limits if players else replace(limits, players=game.min_players)
        )
        if fits:
            found.append((rows[game.id], expansion))
    found.sort(key=lambda item: (_sort_key(item[0]["title"]), item[0]["id"]))
    return {
        "games": [row for row, _ in found],
        "expansions": {row["id"]: expansion for row, expansion in found if expansion},
        "total": len(rows),
        "features": features,
        "wanted": wanted,
        "given": {key: query.get(key, "") for key in FILTERS if key != "f"},
        "filtered": any(query.get(key) for key in FILTERS),
    }


def level_values(database: sqlite3.Connection) -> dict[int, dict[int, float]]:
    """Every game's rated levels: game id -> level id -> 0 to 5."""
    values: dict[int, dict[int, float]] = {}
    for row in database.execute(
        "SELECT game_id, trait_id, strength FROM game_traits"
        " JOIN traits ON traits.id = trait_id WHERE kind = 'level'"
    ):
        values.setdefault(row["game_id"], {})[row["trait_id"]] = row["strength"]
    return values


def personal_matches(
    database: sqlite3.Connection,
    profile: sqlite3.Row | None,
    every: list[ranking.Game] | None = None,
    only: set[int] | None = None,
) -> dict[int, ranking.Suggestion]:
    """How well each game, expansions too, suits the logged-in player, worked out as on the
    suggestions page (D123): best match first, games with something refused or far too much
    last. Empty without a profile, or when the player hasn't said anything yet that a match
    could come from: everything would be 50 %. every: ranking_games(with_lent=True), if the
    caller has it; only: just these game ids."""
    if profile is None:
        return {}
    (player,) = players.load_players(database, [profile["id"]])
    if not (
        player.likes
        or player.no_thanks
        or player.levels
        or player.ratings
        or player.preferred_minutes is not None
    ):
        return {}
    if every is None:
        every = ranking_games(database, with_lent=True)
    each = [game for base in every for game in (base, *base.expansions)]
    if only is not None:
        each = [game for game in each if game.id in only]
    # Only the player's match is used, never whether a game fits limits or the order of the
    # suggestions (which also weighs recent plays and BGG's best player count)
    ranked = ranking.rank([player], each, ranking.Limits(players=1), only_playable=False)
    ranked.sort(
        key=lambda s: (
            bool(s.disliked or s.too_much),
            -s.details["average"],
            s.game.title.casefold(),
            s.game.id,
        )
    )
    return {s.game.id: s for s in ranked}


VIEWS = ("list", "tiles")
VIEW_COOKIE = "games_view"


ORDERS = ("desc", "asc")


def sort_choice(query: Any, fields: list[str]) -> tuple[str, bool]:
    """The field to sort by (the first one unless another is asked for) and whether it goes
    down. The order is its own field (D108); without one, titles go A-Z, everything else most
    first."""
    sort, order = query.get("sort", ""), query.get("order", "")
    # Links from before D108 say "<level>-most" or "<level>-least"
    slug, _, way = sort.rpartition("-")
    if sort not in fields and slug in fields and way in ("most", "least") and not order:
        sort, order = slug, "desc" if way == "most" else "asc"
    sort = sort if sort in fields else fields[0]
    if order not in ORDERS:
        order = "asc" if sort == "title" else "desc"
    return sort, order == "desc"


def _sorted_by_level(
    found: list[sqlite3.Row], values: dict[int, dict[int, float]], level_id: int, most: bool
) -> list[sqlite3.Row]:
    """Games by one level, most or least first; ties keep the title order, unrated games last."""
    rated = [game for game in found if level_id in values.get(game["id"], {})]
    unrated = [game for game in found if level_id not in values.get(game["id"], {})]
    rated.sort(key=lambda game: values[game["id"]][level_id], reverse=most)
    return rated + unrated


@router.get("/games")
def list_games(
    request: Request, database: Database, is_admin: IsAdmin, profile: CurrentProfile
) -> Response:
    # Each game shows its levels as small bars, always in the levels' own order (D95)
    levels = [trait for trait in all_traits(database) if trait["kind"] == "level"]
    values = level_values(database)
    every = ranking_games(database, with_lent=True)
    found = search(database, request.query_params, every)
    # Logged in, each game shows how well it suits the player, who can sort by that (D123)
    matches = personal_matches(database, profile, every)
    # By title, the match or any level (D103), up or down (D108)
    fields = ["title", *(["match"] if matches else []), *(t["slug"] for t in levels)]
    sort, descending = sort_choice(request.query_params, fields)
    by_level = next((trait for trait in levels if trait["slug"] == sort), None)
    if sort == "match":
        best = {game_id: n for n, game_id in enumerate(matches)}
        found["games"].sort(key=lambda game: best[game["id"]], reverse=not descending)
    elif by_level:
        found["games"] = _sorted_by_level(found["games"], values, by_level["id"], descending)
    elif descending:
        found["games"] = found["games"][::-1]
    # List or tiles; a choice is remembered on this device
    asked = request.query_params.get("view", "")
    view = asked if asked in VIEWS else request.cookies.get(VIEW_COOKIE, "")
    view = view if view in VIEWS else "list"
    others = [(key, value) for key, value in request.query_params.multi_items() if key != "view"]
    response = render(
        request,
        "games.html",
        is_admin=is_admin,
        level_traits=levels,
        level_values=values,
        lent=loans.lent_games(database),
        sort=sort,
        descending=descending,
        sort_fields=fields[: len(fields) - len(levels)],
        sort_levels=levels,
        matches=matches,
        sorted_level=by_level["id"] if by_level else None,
        view=view,
        view_links={
            name: "/games?" + urllib.parse.urlencode([*others, ("view", name)]) for name in VIEWS
        },
        **found,
    )
    if asked in VIEWS:
        set_cookie(request, response, VIEW_COOKIE, asked)
    return response


@router.get("/games/{game_id}")
def show_game(
    request: Request,
    database: Database,
    is_admin: IsAdmin,
    profile: CurrentProfile,
    game_id: Annotated[int, Path(ge=1, lt=2**63)],
    place_error: Annotated[str, Query(alias="location")] = "",
) -> Response:
    game = find_game(database, game_id)
    if not game:
        return redirect("/games")
    game_strengths = strengths(database, game_id)
    # Levels show when rated, also at 0 ("not at all"); features only when present
    traits = [
        (trait, game_strengths[trait["id"]])
        for trait in all_traits(database)
        if trait["id"] in game_strengths
        and (trait["kind"] == "level" or game_strengths[trait["id"]])
    ]
    levels = [(trait, strength) for trait, strength in traits if trait["kind"] == "level"]
    tags = database.execute(
        "SELECT tags.* FROM tags JOIN game_tags ON tag_id = tags.id WHERE game_id = ?"
        " ORDER BY name COLLATE NOCASE",
        (game_id,),
    ).fetchall()
    features = database.execute(
        "SELECT DISTINCT traits.* FROM traits JOIN feature_tags ON trait_id = traits.id"
        " JOIN game_tags USING (tag_id) WHERE game_id = ? ORDER BY position",
        (game_id,),
    ).fetchall()
    shown = expansions(database, game_id)
    return render(
        request,
        "game.html",
        game=game,
        bgg_link=bgg_data.linked(database, game_id),
        is_admin=is_admin,
        tags=tags,
        features=features,
        levels=levels,  # always in the levels' own order, like everywhere else (D94)
        expansions=shown,
        base=find_game(database, game["base_game_id"]) if game["base_game_id"] else None,
        stats=history.game_stats(database, game_id),
        matches=personal_matches(database, profile, only={game_id, *(e["id"] for e in shown)}),
        lent=(away := loans.lent_games(database)),
        loan=away.get(game_id),
        location=locations.find(database, game["location_id"]) if game["location_id"] else None,
        places=locations.all_locations(database) if is_admin else [],
        location_gone=is_admin and place_error == "gone",
        borrowers=database.execute("SELECT id, name FROM profiles ORDER BY name_key").fetchall()
        if is_admin
        else [],
    )
