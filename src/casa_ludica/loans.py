"""Games lent to someone with a profile (D102): who has which game, and lent games stay out of
suggestions and lobbies until they are back."""

import sqlite3


def lent_games(database: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    """Every game that is away: game id -> the loan with the borrower's name."""
    return {
        row["game_id"]: row
        for row in database.execute(
            "SELECT loans.*, profiles.name FROM loans JOIN profiles ON profiles.id = profile_id"
            " WHERE returned_on IS NULL"
        )
    }


def borrowed_by(database: sqlite3.Connection, profile_id: int) -> list[sqlite3.Row]:
    """The games someone has at the moment, longest away first."""
    return database.execute(
        "SELECT games.id, games.title, lent_on FROM loans JOIN games ON games.id = game_id"
        " WHERE profile_id = ? AND returned_on IS NULL ORDER BY lent_on, loans.id",
        (profile_id,),
    ).fetchall()


def lend(database: sqlite3.Connection, game_id: int, profile_id: int) -> bool:
    """Lends the game; False when the game or profile is gone or the game is away already."""
    try:
        with database:
            database.execute(
                "INSERT INTO loans (game_id, profile_id)"
                " SELECT ?, ? WHERE EXISTS (SELECT 1 FROM games WHERE id = ?)"
                " AND EXISTS (SELECT 1 FROM profiles WHERE id = ?)",
                (game_id, profile_id, game_id, profile_id),
            )
            return database.execute("SELECT changes()").fetchone()[0] == 1
    except sqlite3.IntegrityError:
        return False


def give_back(database: sqlite3.Connection, game_id: int) -> None:
    with database:
        database.execute(
            "UPDATE loans SET returned_on = date('now') WHERE game_id = ? AND returned_on IS NULL",
            (game_id,),
        )
