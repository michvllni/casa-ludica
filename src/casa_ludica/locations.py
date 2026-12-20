"""Where the games are kept (D114): the admin keeps a list of places and puts each game in one.
Everyone sees the place on the game page; the API reads and changes the same list."""

import sqlite3
import unicodedata

LONGEST = 40


def clean(name: str) -> str | None:
    """The name in a uniform spelling, or None if it can't be used."""
    name = unicodedata.normalize("NFC", " ".join(name.split()))
    return name if name and name.isprintable() and len(name) <= LONGEST else None


def key(name: str) -> str:
    return unicodedata.normalize("NFC", name.casefold())


def all_locations(database: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every place with how many games are there, in alphabetical order."""
    return database.execute(
        "SELECT locations.*, (SELECT count(*) FROM games WHERE location_id = locations.id)"
        " AS games FROM locations ORDER BY name_key"
    ).fetchall()


def find(database: sqlite3.Connection, location_id: int) -> sqlite3.Row | None:
    return database.execute(
        "SELECT locations.*, (SELECT count(*) FROM games WHERE location_id = locations.id)"
        " AS games FROM locations WHERE id = ?",
        (location_id,),
    ).fetchone()


def by_name(database: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    cleaned = clean(name)
    if cleaned is None:
        return None
    return database.execute(
        "SELECT * FROM locations WHERE name_key = ?", (key(cleaned),)
    ).fetchone()


def add(database: sqlite3.Connection, name: str) -> int | None:
    """Adds a place with a cleaned name; None when another place has that name."""
    try:
        with database:
            return database.execute(
                "INSERT INTO locations (name, name_key) VALUES (?, ?)", (name, key(name))
            ).lastrowid
    except sqlite3.IntegrityError:
        return None


def rename(database: sqlite3.Connection, location_id: int, name: str) -> bool | None:
    """Renames a place to a cleaned name: True, False when another place has that name, None
    when there is no such place."""
    try:
        with database:
            changed = database.execute(
                "UPDATE locations SET name = ?, name_key = ? WHERE id = ?",
                (name, key(name), location_id),
            ).rowcount
    except sqlite3.IntegrityError:
        return False
    return True if changed else None


def delete(database: sqlite3.Connection, location_id: int) -> bool:
    """Deletes a place; its games keep no place."""
    with database:
        return database.execute("DELETE FROM locations WHERE id = ?", (location_id,)).rowcount > 0


def place(database: sqlite3.Connection, game_id: int, location_id: int | None) -> bool:
    """Puts a game in a place (None: nowhere). False when the game or the place is gone."""
    with database:
        return (
            database.execute(
                "UPDATE games SET location_id = ? WHERE id = ?"
                " AND (? IS NULL OR EXISTS (SELECT 1 FROM locations WHERE id = ?))",
                (location_id, game_id, location_id, location_id),
            ).rowcount
            > 0
        )
