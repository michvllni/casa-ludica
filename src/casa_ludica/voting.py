"""Voting in a lobby: rounds of games, one vote each, a winner at the end.

1. Everyone votes on the same games, or for "nothing I want to play". Games people suggested
   come in addition to the automatic ones.
2. If at least half of the votes are "nothing", the next games come, as many as before;
   games from earlier rounds stay out.
3. Otherwise the game with the most votes wins; ties go to the better match.
4. After the last round, the game with the most votes in any round wins.

The callers hold the transaction (BEGIN IMMEDIATE) and raise the lobby's version.
"""

import sqlite3
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from casa_ludica import ranking

MAX_ROUNDS = 3

# Ranks the lobby's games for its current members; given by the lobby module. Called without
# arguments it gives the games within the limits, with only_playable=False all of them.
Ranker = Callable[..., list[ranking.Suggestion]]


@dataclass(frozen=True)
class Option:
    game_id: int
    position: int
    score: float


def options(database: sqlite3.Connection, lobby_id: int, round_: int) -> list[Option]:
    return [
        Option(row["game_id"], row["position"], row["score"])
        for row in database.execute(
            "SELECT game_id, position, score FROM lobby_options"
            " WHERE lobby_id = ? AND round = ? ORDER BY position",
            (lobby_id, round_),
        )
    ]


def votes(database: sqlite3.Connection, lobby_id: int, round_: int) -> dict[int, int | None]:
    """Who voted for what in a round: profile id -> game id, None for "nothing"."""
    return {
        row["profile_id"]: row["game_id"]
        for row in database.execute(
            "SELECT profile_id, game_id FROM lobby_votes WHERE lobby_id = ? AND round = ?",
            (lobby_id, round_),
        )
    }


def suggested(database: sqlite3.Connection, lobby_id: int) -> dict[int, list[str]]:
    """Games people suggested, first suggested first: game id -> their names."""
    names: dict[int, list[str]] = {}
    for row in database.execute(
        "SELECT game_id, profiles.name FROM lobby_suggestions"
        " JOIN profiles ON profiles.id = profile_id WHERE lobby_id = ?"
        " ORDER BY suggested_at, lobby_suggestions.rowid",
        (lobby_id,),
    ):
        names.setdefault(row["game_id"], []).append(row["name"])
    return names


def _shown(
    database: sqlite3.Connection, lobby_id: int, before_round: int | None = None
) -> set[int]:
    """Games of earlier rounds (all rounds without before_round)."""
    return {
        row[0]
        for row in database.execute(
            "SELECT game_id FROM lobby_options WHERE lobby_id = ? AND round < ?",
            (lobby_id, before_round if before_round is not None else 1 << 30),
        )
    }


def _next_games(
    database: sqlite3.Connection, lobby: sqlite3.Row, rank: Ranker
) -> list[ranking.Suggestion]:
    """The best games not shown yet, plus the suggested ones not shown yet."""
    shown = _shown(database, lobby["id"])
    fresh = [s for s in rank() if s.game.id not in shown][: lobby["suggestion_count"]]
    taken = shown | {s.game.id for s in fresh}
    extra = [game_id for game_id in suggested(database, lobby["id"]) if game_id not in taken]
    if extra:
        everything = {s.game.id: s for s in rank(only_playable=False)}
        fresh += [everything[game_id] for game_id in extra if game_id in everything]
    return fresh


def _add_round(
    database: sqlite3.Connection, lobby_id: int, round_: int, games: list[ranking.Suggestion]
) -> None:
    database.executemany(
        "INSERT INTO lobby_options (lobby_id, round, game_id, position, score)"
        " VALUES (?, ?, ?, ?, ?)",
        [(lobby_id, round_, s.game.id, n, s.score) for n, s in enumerate(games)],
    )
    database.execute(
        "UPDATE lobbies SET state = 'voting', round = ? WHERE id = ?", (round_, lobby_id)
    )


def start(database: sqlite3.Connection, lobby: sqlite3.Row, rank: Ranker) -> bool:
    """Starts the first round; False if no game fits."""
    games = _next_games(database, lobby, rank)
    if not games:
        return False
    _add_round(database, lobby["id"], 1, games)
    return True


def _decide(database: sqlite3.Connection, lobby_id: int, game_id: int, outcome: str) -> None:
    database.execute(
        "UPDATE lobbies SET state = 'done', winner_id = ?, outcome = ? WHERE id = ?",
        (game_id, outcome, lobby_id),
    )


def _best_so_far(database: sqlite3.Connection, lobby_id: int) -> int | None:
    """The game with the most votes in any one round; ties go to the better match, then the
    earlier round. Without any game votes, the best match of the first round."""
    rows = database.execute(
        "SELECT o.game_id, o.score, o.round, o.position,"
        " (SELECT count(*) FROM lobby_votes v WHERE v.lobby_id = o.lobby_id"
        "  AND v.round = o.round AND v.game_id = o.game_id) AS votes"
        " FROM lobby_options o WHERE o.lobby_id = ?",
        (lobby_id,),
    ).fetchall()
    if not rows:
        return None
    best = min(rows, key=lambda r: (-r["votes"], -r["score"], r["round"], r["position"]))
    return best["game_id"]


def finish_round(database: sqlite3.Connection, lobby: sqlite3.Row, rank: Ranker) -> bool:
    """Counts the current round's votes and moves on; False if nobody has voted yet."""
    round_ = lobby["round"]
    cast = votes(database, lobby["id"], round_)
    if lobby["state"] != "voting" or not cast:
        return False
    nothing = sum(1 for game_id in cast.values() if game_id is None)
    if nothing * 2 < len(cast):
        counts = Counter(game_id for game_id in cast.values() if game_id is not None)
        scores = {o.game_id: (o.score, -o.position) for o in options(database, lobby["id"], round_)}
        winner = max(counts, key=lambda game_id: (counts[game_id], scores.get(game_id, (0, 0))))
        _decide(database, lobby["id"], winner, "votes")
        return True
    games = _next_games(database, lobby, rank) if round_ < MAX_ROUNDS else []
    if games:
        _add_round(database, lobby["id"], round_ + 1, games)
        return True
    best = _best_so_far(database, lobby["id"])
    outcome = "last_round" if round_ >= MAX_ROUNDS else "no_more_games"
    if best is None:  # every game of the vote was deleted meanwhile
        reset(database, lobby["id"])
    else:
        _decide(database, lobby["id"], best, outcome)
    return True


def everyone_voted(database: sqlite3.Connection, lobby: sqlite3.Row) -> bool:
    """Whether every member has voted in the current round (and there is at least one)."""
    row = database.execute(
        "SELECT count(*) AS members, count(v.profile_id) AS voted FROM lobby_members m"
        " LEFT JOIN lobby_votes v ON v.lobby_id = m.lobby_id AND v.round = ?"
        " AND v.profile_id = m.profile_id WHERE m.lobby_id = ?",
        (lobby["round"], lobby["id"]),
    ).fetchone()
    return row["members"] > 0 and row["members"] == row["voted"]


def vote(
    database: sqlite3.Connection, lobby: sqlite3.Row, profile_id: int, game_id: int | None
) -> bool:
    """Records or changes a vote; False if the game is not part of this round."""
    if lobby["state"] != "voting":
        return False
    if game_id is not None and game_id not in {
        o.game_id for o in options(database, lobby["id"], lobby["round"])
    }:
        return False
    database.execute(
        "INSERT INTO lobby_votes (lobby_id, round, profile_id, game_id) VALUES (?, ?, ?, ?)"
        " ON CONFLICT (lobby_id, round, profile_id) DO UPDATE SET game_id = excluded.game_id",
        (lobby["id"], lobby["round"], profile_id, game_id),
    )
    return True


def refill(database: sqlite3.Connection, lobby: sqlite3.Row, rank: Ranker) -> None:
    """A round whose games were all deleted gets the next games instead, under the same number;
    without any left, the best game so far wins."""
    if lobby["state"] != "voting" or options(database, lobby["id"], lobby["round"]):
        return
    database.execute(
        "DELETE FROM lobby_votes WHERE lobby_id = ? AND round = ?", (lobby["id"], lobby["round"])
    )
    games = _next_games(database, lobby, rank)
    if games:
        _add_round(database, lobby["id"], lobby["round"], games)
        return
    best = _best_so_far(database, lobby["id"])
    if best is None:
        reset(database, lobby["id"])
    else:
        _decide(database, lobby["id"], best, "no_more_games")


def reset(database: sqlite3.Connection, lobby_id: int) -> None:
    """Back to choosing: the votes, rounds and suggestions are forgotten."""
    database.execute("DELETE FROM lobby_votes WHERE lobby_id = ?", (lobby_id,))
    database.execute("DELETE FROM lobby_suggestions WHERE lobby_id = ?", (lobby_id,))
    database.execute("DELETE FROM lobby_options WHERE lobby_id = ?", (lobby_id,))
    database.execute(
        "UPDATE lobbies SET state = 'open', round = 0, winner_id = NULL, outcome = NULL,"
        " play_id = NULL WHERE id = ?",
        (lobby_id,),
    )


def suggest(
    database: sqlite3.Connection,
    lobby: sqlite3.Row,
    profile_id: int,
    game_id: int,
    rank: Ranker,
) -> str:
    """Adds someone's suggestion. During a vote the game joins the current round at once.

    Gives "suggested", or why not: "unknown", "doesnt_fit", "shown_before" or "finished".
    """
    if lobby["state"] not in ("open", "voting"):
        return "finished"
    game = next((s for s in rank(only_playable=False) if s.game.id == game_id), None)
    if game is None:
        return "unknown"
    if not game.fits:
        return "doesnt_fit"
    if lobby["state"] == "voting":
        if game_id in _shown(database, lobby["id"], before_round=lobby["round"]):
            return "shown_before"  # rejected games stay out
        database.execute(
            "INSERT OR IGNORE INTO lobby_options (lobby_id, round, game_id, position, score)"
            " SELECT :lobby, :round, :game, coalesce(max(position), -1) + 1, :score"
            " FROM lobby_options WHERE lobby_id = :lobby AND round = :round",
            {"lobby": lobby["id"], "round": lobby["round"], "game": game_id, "score": game.score},
        )
    database.execute(
        "INSERT OR IGNORE INTO lobby_suggestions (lobby_id, game_id, profile_id) VALUES (?, ?, ?)",
        (lobby["id"], game_id, profile_id),
    )
    return "suggested"


def withdraw(
    database: sqlite3.Connection, lobby: sqlite3.Row, profile_id: int, game_id: int
) -> bool:
    """Takes back a suggestion before the vote starts; once voting, it stays."""
    if lobby["state"] != "open":
        return False
    return bool(
        database.execute(
            "DELETE FROM lobby_suggestions WHERE lobby_id = ? AND game_id = ? AND profile_id = ?",
            (lobby["id"], game_id, profile_id),
        ).rowcount
    )
