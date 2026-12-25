"""Lobbies: a game night opens one, everyone joins, the best games show up live on every phone."""

import asyncio
import io
import re
import secrets
import sqlite3
import time
from collections import Counter
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

import segno
from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData

from casa_ludica import db, games, history, profiles, ranking, voting
from casa_ludica.players import load_players
from casa_ludica.suggest import DEFAULT_COUNT, MAX_COUNT, suggestion_context
from casa_ludica.web import (
    CurrentProfile,
    Database,
    Form,
    IsAdmin,
    may_add_profile,
    query_number,
    redirect,
    render,
    text,
)

router = APIRouter()

CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # no I or O, they look like 1 and 0
CODE = re.compile(f"[{CODE_LETTERS}]{{4}}")
ACTIVE = "lobbies.state <> 'closed' AND lobbies.created_at > datetime('now', '-12 hours')"
LIMIT_FIELDS = {  # form field: (column, lowest, highest, step)
    "players": ("players", 1, 99, 1),
    "minutes": ("max_minutes", 5, 1440, 5),
    "age": ("youngest", 0, 99, 1),
    "complexity": ("max_complexity", 0, 5, 0.5),
}
PAGE_SIZE = 50  # games per page of a lobby's game list (D52)
POLL_SECONDS = 1
KEEPALIVE_SECONDS = 15


def find_lobby(database: sqlite3.Connection, code: str) -> sqlite3.Row | None:
    """An active lobby by its code; expired and closed ones count as gone."""
    code = code.upper()
    if not CODE.fullmatch(code):
        return None
    return database.execute(
        f"SELECT * FROM lobbies WHERE code = ? AND {ACTIVE}",  # noqa: S608 - fixed text
        (code,),
    ).fetchone()


def _members(database: sqlite3.Connection, lobby_id: int) -> list[sqlite3.Row]:
    return database.execute(
        "SELECT profiles.id, profiles.name FROM lobby_members JOIN profiles"
        " ON profiles.id = profile_id WHERE lobby_id = ? ORDER BY joined_at, name_key",
        (lobby_id,),
    ).fetchall()


def _changed(database: sqlite3.Connection, lobby_id: int) -> None:
    database.execute("UPDATE lobbies SET version = version + 1 WHERE id = ?", (lobby_id,))


def remove_member(database: sqlite3.Connection, lobby_id: int, profile_id: int) -> bool:
    """Takes someone out of a lobby. If they opened it, whoever has been there longest takes
    over; a lobby nobody is left in closes. False if they weren't a member."""
    removed = database.execute(
        "DELETE FROM lobby_members WHERE lobby_id = ? AND profile_id = ?", (lobby_id, profile_id)
    ).rowcount
    if not removed:
        return False
    # Before the vote, someone's suggestions go with them; once voting, the games stay
    database.execute(
        "DELETE FROM lobby_suggestions WHERE lobby_id = ? AND profile_id = ?"
        " AND (SELECT state FROM lobbies WHERE id = ?) = 'open'",
        (lobby_id, profile_id, lobby_id),
    )
    # During a vote, a vote of someone who left doesn't count; the rest may now be complete.
    # After the result, the votes stay as they were.
    database.execute(
        "DELETE FROM lobby_votes WHERE lobby_id = ? AND profile_id = ?"
        " AND round = (SELECT round FROM lobbies WHERE id = ? AND state = 'voting')",
        (lobby_id, profile_id, lobby_id),
    )
    database.execute(
        "UPDATE lobbies SET host_id = (SELECT profile_id FROM lobby_members WHERE lobby_id = :id"
        " ORDER BY joined_at, rowid LIMIT 1) WHERE id = :id AND host_id = :profile",
        {"id": lobby_id, "profile": profile_id},
    )
    database.execute(
        "UPDATE lobbies SET state = 'closed' WHERE id = ?"
        " AND NOT EXISTS (SELECT 1 FROM lobby_members WHERE lobby_id = lobbies.id)",
        (lobby_id,),
    )
    settle(database, lobby_id)
    _changed(database, lobby_id)
    return True


def remove_old_guests(database: sqlite3.Connection) -> None:
    """Deletes old guests (D14); they leave their lobbies first, so hosts pass on and open
    pages refresh. The caller commits."""
    for guest_id in profiles.old_guests(database):
        for (lobby_id,) in database.execute(
            "SELECT lobby_id FROM lobby_members WHERE profile_id = ?", (guest_id,)
        ).fetchall():
            remove_member(database, lobby_id, guest_id)
        database.execute("DELETE FROM profiles WHERE id = ?", (guest_id,))


def settle(database: sqlite3.Connection, lobby_id: int) -> None:
    """Moves a vote on after people or games went away: refills a round without games and
    counts a round everyone left has voted in."""
    lobby = database.execute(
        f"SELECT * FROM lobbies WHERE id = ? AND {ACTIVE}",  # noqa: S608 - fixed text
        (lobby_id,),
    ).fetchone()
    if not lobby or lobby["state"] != "voting":
        return
    if not voting.options(database, lobby_id, lobby["round"]):
        voting.refill(database, lobby, _ranker(database, lobby))
    elif voting.everyone_voted(database, lobby):
        voting.finish_round(database, lobby, _ranker(database, lobby))


def deleting_game(database: sqlite3.Connection, game_id: int) -> list[int]:
    """Lobbies a game is about to leave; pass them to games_deleted afterwards."""
    return [
        row[0]
        for row in database.execute(
            "SELECT lobby_id FROM lobby_options WHERE game_id = :game"
            " UNION SELECT lobby_id FROM lobby_suggestions WHERE game_id = :game",
            {"game": game_id},
        )
    ]


def games_deleted(database: sqlite3.Connection, lobby_ids: list[int]) -> None:
    for lobby_id in lobby_ids:
        settle(database, lobby_id)
        _changed(database, lobby_id)


def limits_of(lobby: sqlite3.Row, players: list[ranking.Player]) -> ranking.Limits:
    """The lobby's limits for its members (players)."""
    return ranking.Limits(
        # Without a set number, the members count, but a game night has at least two players
        players=lobby["players"] or max(len(players), 2),
        max_minutes=lobby["max_minutes"],
        # Without a set age, the youngest member's (D124)
        youngest=ranking.youngest(players, lobby["youngest"]),
        max_complexity=lobby["max_complexity"],
    )


def _limit_values(form: FormData) -> dict[str, float | int | None]:
    """Limits from the form; empty or unusable fields mean no limit."""
    values: dict[str, float | int | None] = {}
    for field, (column, lowest, highest, step) in LIMIT_FIELDS.items():
        number = query_number(text(form, field), lowest, highest, step)
        values[column] = None if number is None else (number if step < 1 else int(number))
    count = query_number(text(form, "count"), 1, MAX_COUNT)
    values["suggestion_count"] = int(count) if count else DEFAULT_COUNT
    return values


def _ranker(database: sqlite3.Connection, lobby: sqlite3.Row) -> voting.Ranker:
    """Ranks all games for the lobby's members as they are when called."""

    def rank(*, only_playable: bool = True) -> list[ranking.Suggestion]:
        members = _members(database, lobby["id"])
        players = load_players(database, [member["id"] for member in members])
        limits = limits_of(lobby, players)
        return ranking.rank(
            players, games.ranking_games(database), limits, only_playable=only_playable
        )

    return rank


def _voting_context(
    database: sqlite3.Connection,
    lobby: sqlite3.Row,
    players: list[ranking.Player],
    limits: ranking.Limits,
    profile: sqlite3.Row | None = None,
) -> dict[str, object]:
    """The games of the current round with their notes, and who voted; after the vote, the
    play it became and the person's stars for it."""
    option_rows = voting.options(database, lobby["id"], lobby["round"])
    wanted = {o.game_id for o in option_rows}
    ranked = ranking.rank(
        players,
        [g for g in games.ranking_games(database, with_lent=True) if g.id in wanted],
        limits,
        only_playable=False,
    )
    by_game = {s.game.id: s for s in ranked}
    shown = [by_game[o.game_id] for o in option_rows if o.game_id in by_game]
    cast = voting.votes(database, lobby["id"], lobby["round"])
    tally = Counter(cast.values())
    winner = None
    if lobby["winner_id"] is not None:
        winner = next(
            (
                g
                for g in games.ranking_games(database, with_lent=True)
                if g.id == lobby["winner_id"]
            ),
            None,
        )
    return {
        "options": shown,
        "fits": {id(s): ranking.playable(s.game, limits)[0] for s in shown},
        "disliking": {id(s): {player_id for player_id, _ in s.disliked} for s in shown},
        "overloaded": {id(s): {player_id for player_id, _ in s.too_much} for s in shown},
        "votes": cast,
        "tally": tally,
        "winner": winner,
        "max_rounds": voting.MAX_ROUNDS,
        "play": lobby["play_id"]
        and database.execute("SELECT * FROM plays WHERE id = ?", (lobby["play_id"],)).fetchone(),
        "my_stars": lobby["play_id"]
        and profile
        and history.my_stars(database, lobby["play_id"], profile["id"]),
    }


def _live_context(
    database: sqlite3.Connection, lobby: sqlite3.Row, profile: sqlite3.Row | None
) -> dict[str, object]:
    members = _members(database, lobby["id"])
    players = load_players(database, [member["id"] for member in members])
    limits = limits_of(lobby, players)
    context: dict[str, object] = {
        "lobby": lobby,
        "members": members,
        "profile": profile,
        "is_member": bool(profile) and any(m["id"] == profile["id"] for m in members),
        "is_host": bool(profile) and lobby["host_id"] == profile["id"],
        **suggestion_context(database, players, limits, lobby["suggestion_count"]),
    }
    names = voting.suggested(database, lobby["id"])
    context["suggested_names"] = names
    context["extra"] = []
    if lobby["state"] == "open" and names:
        # Suggested games outside the top list come on top of it (D52)
        top = {s.game.id for s in context["suggestions"]}
        wanted = [game_id for game_id in names if game_id not in top]
        ranked = {
            s.game.id: s
            for s in ranking.rank(
                players,
                # Before the vote, a game lent meanwhile drops out, as it would when voting starts
                [g for g in games.ranking_games(database) if g.id in wanted],
                limits,
                only_playable=False,
            )
        }
        extra = [ranked[game_id] for game_id in wanted if game_id in ranked]
        context["extra"] = extra
        context["disliking"] |= {id(s): {p for p, _ in s.disliked} for s in extra}
        context["overloaded"] |= {id(s): {p for p, _ in s.too_much} for s in extra}
    if lobby["state"] != "open":
        context |= _voting_context(database, lobby, players, limits, profile)
    return context


@router.get("/lobbies")
def list_lobbies(request: Request, database: Database, profile: CurrentProfile) -> Response:
    lobbies = database.execute(
        "SELECT lobbies.code, profiles.name AS host,"  # noqa: S608 - ACTIVE is fixed text
        " (SELECT count(*) FROM lobby_members WHERE lobby_id = lobbies.id) AS members"
        " FROM lobbies LEFT JOIN profiles ON profiles.id = host_id"
        f" WHERE {ACTIVE} ORDER BY lobbies.created_at DESC"
    ).fetchall()
    return render(
        request,
        "lobbies.html",
        lobbies=lobbies,
        profile=profile,
        max_count=MAX_COUNT,
        default_count=DEFAULT_COUNT,
    )


@router.get("/lobbies/join")
def join_by_code(database: Database, code: str = "") -> Response:
    code = "".join(code.split()).upper()
    if find_lobby(database, code):
        return redirect(f"/lobbies/{code}")
    return redirect("/lobbies?missing=1")


@router.post("/lobbies")
def open_lobby(database: Database, form: Form, profile: CurrentProfile) -> Response:
    if not profile:
        return redirect("/")
    values = _limit_values(form)
    with database:
        database.execute("BEGIN IMMEDIATE")
        remove_old_guests(database)
        # Closed and expired lobbies are of no further use
        database.execute(f"DELETE FROM lobbies WHERE NOT ({ACTIVE})")  # noqa: S608
        while True:
            code = "".join(secrets.choice(CODE_LETTERS) for _ in range(4))
            if not database.execute("SELECT 1 FROM lobbies WHERE code = ?", (code,)).fetchone():
                break
        lobby_id = database.execute(
            "INSERT INTO lobbies (code, host_id, players, max_minutes, youngest, max_complexity,"
            " suggestion_count) VALUES (:code, :host, :players, :max_minutes, :youngest,"
            " :max_complexity, :suggestion_count)",
            {**values, "code": code, "host": profile["id"]},
        ).lastrowid
        database.execute(
            "INSERT INTO lobby_members (lobby_id, profile_id) VALUES (?, ?)",
            (lobby_id, profile["id"]),
        )
    return redirect(f"/lobbies/{code}")


@router.get("/lobbies/{code}")
def show_lobby(
    request: Request, database: Database, profile: CurrentProfile, is_admin: IsAdmin, code: str
) -> Response:
    lobby = find_lobby(database, code)
    if not lobby:
        return render(request, "lobby_gone.html", status=404)
    if lobby["code"] != code:
        return redirect(f"/lobbies/{lobby['code']}")
    return _lobby_page(request, database, lobby, profile, is_admin=is_admin)


def _lobby_page(
    request: Request,
    database: sqlite3.Connection,
    lobby: sqlite3.Row,
    profile: sqlite3.Row | None,
    status: int = 200,
    is_admin: bool = False,
    **extra: object,
) -> Response:
    features = [t for t in games.all_traits(database) if t["kind"] == "feature"]
    return render(
        request,
        "lobby.html",
        status=status,
        max_count=MAX_COUNT,
        features=features,
        is_admin=is_admin,
        guest={"name": "", "error": None, "chosen": {}} | extra,
        **_live_context(database, lobby, profile),
    )


# form value: choice; "0" (don't care) saves nothing (D105); "2" must have (D130)
GUEST_CHOICES = {"2": 2, "1": 1, "-1": -1}


@router.post("/lobbies/{code}/guest")
def join_as_guest(
    request: Request,
    database: Database,
    form: Form,
    profile: CurrentProfile,
    is_admin: IsAdmin,
    code: str,
) -> Response:
    """Someone without a profile joins with a name and a few quick answers (D58)."""
    lobby = find_lobby(database, code)
    if not lobby:
        return redirect("/lobbies?missing=1")
    if profile:  # already someone: a form from an old page shouldn't switch to a new guest
        return redirect(f"/lobbies/{lobby['code']}")
    entered = text(form, "name")
    name = profiles.clean_name(entered)
    features = [t for t in games.all_traits(database) if t["kind"] == "feature"]
    chosen = {
        t["id"]: text(form, f"feel-{t['id']}")
        for t in features
        if text(form, f"feel-{t['id']}") in GUEST_CHOICES
    }

    def failed(error: str) -> Response:
        return _lobby_page(
            request,
            database,
            lobby,
            profile,
            422,
            is_admin,
            name=name or entered,
            error=error,
            chosen=chosen,
        )

    if not name:
        return failed("error_name")
    if not may_add_profile(request, database, profiles.name_key(name)):
        return failed("error_too_many_profiles")
    try:
        with database:
            database.execute("BEGIN IMMEDIATE")
            guest_id = database.execute(
                "INSERT INTO profiles (name, name_key, is_guest) VALUES (?, ?, 1)",
                (name, profiles.name_key(name)),
            ).lastrowid
            database.executemany(
                "INSERT INTO preferences (profile_id, trait_id, choice) VALUES (?, ?, ?)",
                [(guest_id, trait_id, GUEST_CHOICES[v]) for trait_id, v in chosen.items()],
            )
            if find_lobby(database, code):
                database.execute(
                    "INSERT INTO lobby_members (lobby_id, profile_id) VALUES (?, ?)",
                    (lobby["id"], guest_id),
                )
                _changed(database, lobby["id"])
            return profiles.start_session(
                request, database, guest_id, None, f"/lobbies/{lobby['code']}"
            )
    except sqlite3.IntegrityError:
        return failed("error_guest_name_taken")


@router.get("/lobbies/{code}/qr.svg")
def qr_code(request: Request, database: Database, code: str) -> Response:
    """The lobby's address as a QR code, for joining with a phone camera."""
    lobby = find_lobby(database, code)
    if not lobby:
        return Response(status_code=404)
    address = str(request.url_for("show_lobby", code=lobby["code"]))
    picture = io.BytesIO()
    segno.make(address, error="m").save(picture, kind="svg", scale=6, border=2, xmldecl=False)
    return Response(
        picture.getvalue(),
        media_type="image/svg+xml",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/lobbies/{code}/live")
def live_part(request: Request, database: Database, profile: CurrentProfile, code: str) -> Response:
    """The part of the lobby page that changes, for pages that are already open."""
    lobby = find_lobby(database, code)
    if not lobby:
        return Response(status_code=404)
    return render(request, "_lobby_live.html", **_live_context(database, lobby, profile))


@router.post("/lobbies/{code}/join")
def join(database: Database, profile: CurrentProfile, code: str) -> Response:
    lobby = find_lobby(database, code)
    if not lobby:
        return redirect("/lobbies?missing=1")
    if not profile:
        return redirect("/")
    with database:
        added = database.execute(
            "INSERT OR IGNORE INTO lobby_members (lobby_id, profile_id) VALUES (?, ?)",
            (lobby["id"], profile["id"]),
        ).rowcount
        if added:
            _changed(database, lobby["id"])
    return redirect(f"/lobbies/{lobby['code']}")


@router.post("/lobbies/{code}/leave")
def leave(database: Database, profile: CurrentProfile, code: str) -> Response:
    lobby = find_lobby(database, code)
    if lobby and profile:
        with database:
            database.execute("BEGIN IMMEDIATE")
            lobby = find_lobby(database, code)
            if lobby:
                remove_member(database, lobby["id"], profile["id"])
    return redirect("/lobbies")


@router.post("/lobbies/{code}/settings")
def change_settings(database: Database, form: Form, profile: CurrentProfile, code: str) -> Response:
    lobby = find_lobby(database, code)
    if not lobby:
        return redirect("/lobbies?missing=1")
    # Limits only change before voting; the games of a round stay fixed
    if profile and lobby["host_id"] == profile["id"] and lobby["state"] == "open":
        with database:
            database.execute(
                "UPDATE lobbies SET players = :players, max_minutes = :max_minutes,"
                " youngest = :youngest, max_complexity = :max_complexity,"
                " suggestion_count = :suggestion_count, version = version + 1 WHERE id = :id",
                {**_limit_values(form), "id": lobby["id"]},
            )
    return redirect(f"/lobbies/{lobby['code']}")


@router.post("/lobbies/{code}/close")
def close(database: Database, profile: CurrentProfile, is_admin: IsAdmin, code: str) -> Response:
    """Whoever opened the lobby, or an admin, closes it for everyone (D132)."""
    lobby = find_lobby(database, code)
    if lobby and (is_admin or (profile and lobby["host_id"] == profile["id"])):
        with database:
            database.execute(
                "UPDATE lobbies SET state = 'closed', version = version + 1 WHERE id = ?",
                (lobby["id"],),
            )
    return redirect("/lobbies")


def _host_action(
    database: sqlite3.Connection,
    profile: sqlite3.Row | None,
    code: str,
    action: Callable[[sqlite3.Row], object],
    failed: str = "",
) -> Response:
    """Runs an action of whoever opened the lobby inside one write transaction; an action
    that gives False changed nothing, and the page then shows the "failed" message."""
    lobby = find_lobby(database, code)
    if not lobby:
        return redirect("/lobbies?missing=1")
    if profile and lobby["host_id"] == profile["id"]:
        with database:
            database.execute("BEGIN IMMEDIATE")
            lobby = find_lobby(database, code)
            if lobby and action(lobby) is not False:
                _changed(database, lobby["id"])
            elif lobby and failed:
                return redirect(f"/lobbies/{lobby['code']}?{failed}=1")
    return redirect(f"/lobbies/{code.upper()}")


def _same_round(form: FormData, lobby: sqlite3.Row) -> bool:
    """Whether a form was sent from a page showing the current round, not an older one."""
    return lobby["state"] == "voting" and text(form, "round") == str(lobby["round"])


@router.post("/lobbies/{code}/start")
def start_voting(database: Database, profile: CurrentProfile, code: str) -> Response:
    def start(lobby: sqlite3.Row) -> bool:
        return lobby["state"] == "open" and voting.start(database, lobby, _ranker(database, lobby))

    return _host_action(database, profile, code, start, failed="nothing")


@router.post("/lobbies/{code}/end-round")
def end_round(database: Database, form: Form, profile: CurrentProfile, code: str) -> Response:
    def end(lobby: sqlite3.Row) -> bool:
        return _same_round(form, lobby) and voting.finish_round(
            database, lobby, _ranker(database, lobby)
        )

    return _host_action(database, profile, code, end)


@router.post("/lobbies/{code}/played")
def played(database: Database, profile: CurrentProfile, code: str) -> Response:
    """The host confirms the result is being played: it goes into everyone's history (D59)."""

    def log(lobby: sqlite3.Row) -> bool:
        if lobby["state"] != "done" or lobby["play_id"] or lobby["winner_id"] is None:
            return False
        members = [member["id"] for member in _members(database, lobby["id"])]
        play_id = history.log_play(database, lobby["winner_id"], members)
        database.execute("UPDATE lobbies SET play_id = ? WHERE id = ?", (play_id, lobby["id"]))
        return True

    return _host_action(database, profile, code, log)


@router.post("/lobbies/{code}/again")
def vote_again(database: Database, profile: CurrentProfile, code: str) -> Response:
    def again(lobby: sqlite3.Row) -> bool:
        if lobby["state"] != "done":  # a page from before the result
            return False
        voting.reset(database, lobby["id"])
        return True

    return _host_action(database, profile, code, again)


@router.post("/lobbies/{code}/vote")
def cast_vote(database: Database, form: Form, profile: CurrentProfile, code: str) -> Response:
    lobby = find_lobby(database, code)
    if not lobby:
        return redirect("/lobbies?missing=1")
    choice = text(form, "game")
    game_id = int(choice) if choice.isdecimal() and len(choice) < 19 else None
    if profile and (choice == "none" or game_id is not None):
        with database:
            database.execute("BEGIN IMMEDIATE")
            lobby = find_lobby(database, code)
            member = (
                lobby
                and database.execute(
                    "SELECT 1 FROM lobby_members WHERE lobby_id = ? AND profile_id = ?",
                    (lobby["id"], profile["id"]),
                ).fetchone()
            )
            if not (lobby and _same_round(form, lobby)):
                return redirect(f"/lobbies/{code.upper()}?stale=1")
            if member and voting.vote(database, lobby, profile["id"], game_id):
                if voting.everyone_voted(database, lobby):
                    voting.finish_round(database, lobby, _ranker(database, lobby))
                _changed(database, lobby["id"])
    return redirect(f"/lobbies/{code.upper()}")


def _game_states(
    database: sqlite3.Connection,
    lobby: sqlite3.Row,
    profile: sqlite3.Row | None,
    automatic: set[int],
    ranked: list[ranking.Suggestion],
    limits: ranking.Limits,
) -> dict[int, str]:
    """What the game list offers for each game: a key for a note, or "suggest" for the button."""
    mine = set()
    if profile:
        mine = {
            row[0]
            for row in database.execute(
                "SELECT game_id FROM lobby_suggestions WHERE lobby_id = ? AND profile_id = ?",
                (lobby["id"], profile["id"]),
            )
        }
    current = {o.game_id for o in voting.options(database, lobby["id"], lobby["round"])}
    earlier = {
        row[0]
        for row in database.execute(
            "SELECT game_id FROM lobby_options WHERE lobby_id = ? AND round < ?",
            (lobby["id"], lobby["round"]),
        )
    }
    states = {}
    for s in ranked:
        game_id = s.game.id
        if lobby["state"] == "voting" and game_id in earlier:
            states[game_id] = "earlier"
        elif game_id in mine:
            states[game_id] = "mine"
        elif lobby["state"] == "open" and game_id in automatic:
            states[game_id] = "top"
        elif lobby["state"] == "voting" and game_id in current:
            states[game_id] = "in_vote"
        elif not s.fits:
            states[game_id] = "why_" + (ranking.why_not(s.game, limits) or "players")
        else:
            states[game_id] = "suggest"
    return states


@router.get("/lobbies/{code}/games")
def lobby_games(
    request: Request, database: Database, profile: CurrentProfile, code: str
) -> Response:
    """The whole collection with each game's match for the lobby, to suggest games (D52)."""
    lobby = find_lobby(database, code)
    if not lobby:
        return render(request, "lobby_gone.html", status=404)
    query = request.query_params
    members = _members(database, lobby["id"])
    players = load_players(database, [member["id"] for member in members])
    limits = limits_of(lobby, players)
    every = games.ranking_games(database)
    found = games.search(database, query, every)
    wanted = {row["id"] for row in found["games"]}
    ranked = ranking.rank(
        players, [g for g in every if g.id in wanted], limits, only_playable=False
    )
    # By match, title or any level (D103), up or down (D108)
    levels = [trait for trait in games.all_traits(database) if trait["kind"] == "level"]
    sort, descending = games.sort_choice(query, ["match", "title", *(t["slug"] for t in levels)])
    if sort != "match":
        order = {row["id"]: n for n, row in enumerate(found["games"])}
        ranked.sort(key=lambda s: order[s.game.id])  # by title
    if sort in ("match", "title"):
        # The ranking is best first; titles are A-Z
        if descending != (sort == "match"):
            ranked.reverse()
    else:  # a level: ties keep the title order, unrated games last
        rated = [s for s in ranked if sort in s.game.strengths]
        rated.sort(key=lambda s: s.game.strengths[sort], reverse=descending)
        ranked = rated + [s for s in ranked if sort not in s.game.strengths]
    # Showing every game with its notes takes too long for big collections (D52)
    pages = max(1, -(-len(ranked) // PAGE_SIZE))
    asked = query.get("page", "")
    # Any whole number counts, a too high one as the last page
    if asked.isascii() and asked.isdecimal():
        page = pages if len(asked) > 9 else min(max(int(asked), 1), pages)
    else:
        page = 1
    total_found = len(ranked)
    ranked = ranked[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
    automatic = set()
    if lobby["state"] == "open":
        best = ranking.rank(players, every, limits)[: lobby["suggestion_count"]]
        automatic = {s.game.id for s in best}
    is_member = bool(profile) and any(m["id"] == profile["id"] for m in members)
    kept = [(k, v) for k, v in query.multi_items() if k not in ("done", "page")]
    return render(
        request,
        "lobby_games.html",
        **found,
        lobby=lobby,
        profile=profile,
        is_member=is_member,
        sort=sort,
        descending=descending,
        sort_fields=["match", "title"],
        sort_levels=levels,
        # Sorted by a level: each game says its value, so the order can be read (D108)
        sorted_trait=next((trait for trait in levels if trait["slug"] == sort), None),
        search_action=f"/lobbies/{lobby['code']}/games",
        ranked=ranked,
        states=_game_states(database, lobby, profile, automatic, ranked, limits),
        players={player.id: player for player in players},
        disliking={id(s): {p for p, _ in s.disliked} for s in ranked},
        overloaded={id(s): {p for p, _ in s.too_much} for s in ranked},
        suggested_names=voting.suggested(database, lobby["id"]),
        traits={row["slug"]: row for row in games.all_traits(database)},
        back=urlencode([(k, v) for k, v in query.multi_items() if k != "done"]),
        page=page,
        pages=pages,
        page_size=PAGE_SIZE,
        total_found=total_found,
        page_link=lambda n: "?" + urlencode([*kept, ("page", n)]),
        done=query.get("done", ""),
    )


def _back_to_list(code: str, form: FormData, done: str, game_id: int | None) -> Response:
    """Back to the game list with the same search, a message and the game in view."""
    kept = [(k, v) for k, v in parse_qsl(text(form, "back")) if k != "done"]
    address = f"/lobbies/{code}/games?{urlencode([*kept, ('done', done)])}"
    return redirect(address + (f"#game-{game_id}" if game_id else ""))


def _game_choice(form: FormData) -> int | None:
    choice = text(form, "game")
    return int(choice) if choice.isdecimal() and len(choice) < 19 else None


@router.post("/lobbies/{code}/suggest")
def suggest_game(database: Database, form: Form, profile: CurrentProfile, code: str) -> Response:
    lobby = find_lobby(database, code)
    if not lobby:
        return redirect("/lobbies?missing=1")
    game_id = _game_choice(form)
    result = "not_member" if not profile else "unknown"
    if profile and game_id is not None:
        with database:
            database.execute("BEGIN IMMEDIATE")
            lobby = find_lobby(database, code)
            member = (
                lobby
                and database.execute(
                    "SELECT 1 FROM lobby_members WHERE lobby_id = ? AND profile_id = ?",
                    (lobby["id"], profile["id"]),
                ).fetchone()
            )
            result = "not_member"
            if member:
                result = voting.suggest(
                    database, lobby, profile["id"], game_id, _ranker(database, lobby)
                )
                if result == "suggested":
                    _changed(database, lobby["id"])
    return _back_to_list(code.upper(), form, result, game_id)


@router.post("/lobbies/{code}/withdraw")
def withdraw_game(database: Database, form: Form, profile: CurrentProfile, code: str) -> Response:
    lobby = find_lobby(database, code)
    if not lobby:
        return redirect("/lobbies?missing=1")
    game_id = _game_choice(form)
    done = "not_withdrawn"
    if profile and game_id is not None:
        with database:
            database.execute("BEGIN IMMEDIATE")
            lobby = find_lobby(database, code)
            if lobby and voting.withdraw(database, lobby, profile["id"], game_id):
                _changed(database, lobby["id"])
                done = "withdrawn"
    return _back_to_list(code.upper(), form, done, game_id)


def _version(path: Path, code: str) -> int | None:
    """The lobby's version, or None when it is closed or expired."""
    connection = db.connect(path)
    try:
        lobby = find_lobby(connection, code)
        return lobby["version"] if lobby else None
    finally:
        connection.close()


@router.get("/lobbies/{code}/events")
async def events(request: Request, code: str) -> Response:
    """Server-sent events: the lobby's version whenever it changes, "gone" when it ends.

    Each connection checks the database once a second and ends after a while; browsers
    reconnect on their own, which also covers phones that were locked for some time.
    """
    path = request.app.state.database
    seconds = request.app.state.lobby_stream_seconds

    async def stream() -> AsyncIterator[str]:
        yield "retry: 2000\n\n"
        started = quiet = time.monotonic()
        last = -1
        while time.monotonic() - started < seconds:
            version = await run_in_threadpool(_version, path, code)
            if version is None:
                yield "event: gone\ndata: \n\n"
                return
            if version != last:
                last, quiet = version, time.monotonic()
                yield f"event: version\ndata: {version}\n\n"
            elif time.monotonic() - quiet > KEEPALIVE_SECONDS:
                quiet = time.monotonic()
                yield ": still here\n\n"
            if await request.is_disconnected():
                return
            await asyncio.sleep(POLL_SECONDS)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
