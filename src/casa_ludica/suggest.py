"""Page to try the ranking: pick players and limits, see the best games. Becomes the lobby later."""

import sqlite3

from fastapi import APIRouter, Request, Response

from casa_ludica import games, ranking
from casa_ludica.web import CurrentProfile, Database, query_number, render

router = APIRouter()

MAX_PLAYERS = 99
DEFAULT_COUNT = 3
RECENT_DAYS = 14  # plays this recent make a game give way to others (D61)
MAX_COUNT = 20


def load_players(database: sqlite3.Connection, ids: list[int]) -> list[ranking.Player]:
    if not ids:
        return []
    marks = ", ".join("?" * len(ids))
    rows = database.execute(
        f"SELECT * FROM profiles WHERE id IN ({marks}) ORDER BY name_key",  # noqa: S608
        ids,
    ).fetchall()
    preferences = database.execute(
        f"SELECT profile_id, slug, choice FROM preferences JOIN traits"  # noqa: S608
        f" ON traits.id = trait_id WHERE profile_id IN ({marks})",
        ids,
    ).fetchall()
    levels = database.execute(
        f"SELECT profile_id, slug, level FROM level_preferences JOIN traits"  # noqa: S608
        f" ON traits.id = trait_id WHERE profile_id IN ({marks})",
        ids,
    ).fetchall()
    ratings: dict[int, dict[int, float]] = {}
    for p in database.execute(
        f"SELECT profile_id, game_id, avg(stars) AS stars FROM play_players"  # noqa: S608
        f" JOIN plays ON plays.id = play_id WHERE stars IS NOT NULL AND profile_id IN ({marks})"
        " GROUP BY profile_id, game_id",
        ids,
    ):
        ratings.setdefault(p["profile_id"], {})[p["game_id"]] = p["stars"]
    recent: dict[int, set[int]] = {}
    for p in database.execute(
        f"SELECT DISTINCT profile_id, game_id FROM play_players"  # noqa: S608
        f" JOIN plays ON plays.id = play_id WHERE profile_id IN ({marks})"
        f" AND played_on >= date('now', 'localtime', '-{RECENT_DAYS} days')",
        ids,
    ):
        recent.setdefault(p["profile_id"], set()).add(p["game_id"])
    players = []
    for row in rows:
        mine = [p for p in preferences if p["profile_id"] == row["id"]]
        players.append(
            ranking.Player(
                id=row["id"],
                name=row["name"],
                likes=frozenset(p["slug"] for p in mine if p["choice"] == 1),
                no_thanks=frozenset(p["slug"] for p in mine if p["choice"] == -1),
                preferred_minutes=row["preferred_minutes"],
                levels={p["slug"]: p["level"] for p in levels if p["profile_id"] == row["id"]},
                ratings=ratings.get(row["id"], {}),
                recent=frozenset(recent.get(row["id"], ())),
            )
        )
    return players


def _count(value: str) -> int:
    """Number of suggestions: whole numbers are kept within 1 to 20, anything else gives 3."""
    try:
        number = float(value)
    except ValueError:
        return DEFAULT_COUNT
    if not number.is_integer():
        return DEFAULT_COUNT
    return int(min(max(number, 1), MAX_COUNT))


@router.get("/suggest")
def suggest(request: Request, database: Database, profile: CurrentProfile) -> Response:
    query = request.query_params
    profiles = database.execute("SELECT id, name FROM profiles ORDER BY name_key").fetchall()
    known = {row["id"] for row in profiles}
    chosen = [int(v) for v in query.getlist("p") if v.isdecimal() and int(v) in known]
    # "sent" tells a form with nobody ticked apart from a first visit
    if "sent" not in query and "p" not in query and profile:
        chosen = [profile["id"]]
    players = load_players(database, chosen)

    count = query_number(query.get("players", ""), 1, MAX_PLAYERS)
    minutes = query_number(query.get("minutes", ""), 5, 1440)
    youngest = query_number(query.get("age", ""), 0, 99)
    complexity = query_number(query.get("complexity", ""), 0, 5, 0.5)
    count_shown = _count(query.get("count", ""))
    limits = ranking.Limits(
        # Game nights have at least two players, even when only one profile is chosen
        players=int(count) if count else max(len(players), 2),
        max_minutes=int(minutes) if minutes else None,
        youngest=int(youngest) if youngest is not None else None,
        max_complexity=complexity,
    )
    return render(
        request,
        "suggest.html",
        profiles=profiles,
        chosen=chosen,
        given={key: query.get(key, "") for key in ("players", "minutes", "age", "complexity")},
        count_shown=count_shown,
        max_count=MAX_COUNT,
        **suggestion_context(database, players, limits, count_shown),
    )


def suggestion_context(
    database: sqlite3.Connection,
    players: list[ranking.Player],
    limits: ranking.Limits,
    count: int,
) -> dict[str, object]:
    """What the suggestion list (_suggestions.html) needs: the best games and the notes on them."""
    suggestions = ranking.rank(players, games.ranking_games(database), limits)
    shown = suggestions[:count]
    return {
        "players": {player.id: player for player in players},
        "limits": limits,
        "suggestions": shown,
        "disliking": {id(s): {player_id for player_id, _ in s.disliked} for s in shown},
        "overloaded": {id(s): {player_id for player_id, _ in s.too_much} for s in shown},
        "total": len(suggestions),
        "traits": {row["slug"]: row for row in games.all_traits(database)},
    }
