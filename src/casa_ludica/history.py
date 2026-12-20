"""Game history: which game was played when and by whom (D59), and how they liked it (D60)."""

import datetime
import re
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Path, Request, Response

from casa_ludica.web import CurrentProfile, Database, Form, redirect, render, text

router = APIRouter()

PlayId = Annotated[int, Path(ge=1, lt=2**63)]
BACK = re.compile(r"/lobbies/[A-Z]{4}|/me/plays")


def log_play(
    database: sqlite3.Connection,
    game_id: int,
    profile_ids: list[int],
    played_on: datetime.date | None = None,
) -> int:
    """Records that these people played the game, today (local time) unless another day is
    given. The caller commits."""
    day = played_on or datetime.date.today()
    play_id = database.execute(
        "INSERT INTO plays (game_id, played_on) VALUES (?, ?)", (game_id, day.isoformat())
    ).lastrowid
    database.executemany(
        "INSERT INTO play_players (play_id, profile_id) VALUES (?, ?)",
        [(play_id, profile_id) for profile_id in profile_ids],
    )
    return play_id


def game_stats(database: sqlite3.Connection, game_id: int) -> sqlite3.Row:
    """How often a game was played, when last, and its average stars (None without ratings)."""
    return database.execute(
        "SELECT count(DISTINCT plays.id) AS plays, max(played_on) AS last,"
        " avg(stars) AS stars, count(stars) AS ratings"
        " FROM plays LEFT JOIN play_players ON play_id = plays.id WHERE game_id = ?",
        (game_id,),
    ).fetchone()


def my_stars(database: sqlite3.Connection, play_id: int, profile_id: int) -> int | None:
    """The person's stars for a play: 0 if they played but didn't rate, None if not a player."""
    row = database.execute(
        "SELECT coalesce(stars, 0) FROM play_players WHERE play_id = ? AND profile_id = ?",
        (play_id, profile_id),
    ).fetchone()
    return row[0] if row else None


@router.post("/plays/{play_id}/rate")
def rate(database: Database, form: Form, profile: CurrentProfile, play_id: PlayId) -> Response:
    """One to five stars from someone who played; a new rating replaces the old one."""
    back = text(form, "back")
    target = back if BACK.fullmatch(back) else "/me/plays"
    stars = text(form, "stars")
    if profile and stars in {"1", "2", "3", "4", "5"}:
        with database:
            database.execute(
                "UPDATE play_players SET stars = ? WHERE play_id = ? AND profile_id = ?",
                (int(stars), play_id, profile["id"]),
            )
    return redirect(target)


@router.get("/me/plays")
def my_plays(request: Request, database: Database, profile: CurrentProfile) -> Response:
    if not profile:
        return redirect("/")
    plays = database.execute(
        "SELECT plays.id, plays.played_on, games.id AS game_id, games.title, mine.stars,"
        " (SELECT group_concat(name, ', ') FROM ("
        "   SELECT profiles.name FROM play_players others JOIN profiles"
        "   ON profiles.id = others.profile_id WHERE others.play_id = plays.id"
        "   AND others.profile_id <> mine.profile_id ORDER BY profiles.name_key)) AS others"
        " FROM play_players mine JOIN plays ON plays.id = mine.play_id"
        " JOIN games ON games.id = plays.game_id"
        " WHERE mine.profile_id = ? ORDER BY plays.played_on DESC, plays.id DESC LIMIT 100",
        (profile["id"],),
    ).fetchall()
    return render(request, "plays.html", profile=profile, plays=plays)
