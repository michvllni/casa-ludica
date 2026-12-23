"""Players for the ranking, loaded from their profiles."""

import sqlite3
from datetime import date

from casa_ludica import ranking

RECENT_DAYS = 14  # plays this recent make a game give way to others (D61)


def age(birth_date: str | None, today: date | None = None) -> int | None:
    """Full years since the date of birth (an ISO date), or None without one (D124)."""
    if not birth_date:
        return None
    born = date.fromisoformat(birth_date)
    today = today or date.today()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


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
                likes=frozenset(p["slug"] for p in mine if p["choice"] >= 1),
                musts=frozenset(p["slug"] for p in mine if p["choice"] == 2),
                no_thanks=frozenset(p["slug"] for p in mine if p["choice"] == -1),
                preferred_minutes=row["preferred_minutes"],
                levels={p["slug"]: p["level"] for p in levels if p["profile_id"] == row["id"]},
                ratings=ratings.get(row["id"], {}),
                recent=frozenset(recent.get(row["id"], ())),
                age=age(row["birth_date"]),
            )
        )
    return players
