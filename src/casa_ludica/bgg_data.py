"""BGG data in the database: linking a game, updating it, and deleting all of it.

Nothing from BGG is copied into our own fields. Pages read BGG's values where ours are missing,
so deleting the bgg_games rows and the bgg covers folder removes every trace (see delete_all).
"""

import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

from casa_ludica import bgg, db

COVERS = "bgg"  # folder in the covers folder


@dataclass(frozen=True)
class Linked:
    bgg_id: int
    game: bgg.Game
    cover: str | None  # path under the covers folder, such as bgg/13.jpg


def linked(database: sqlite3.Connection, game_id: int) -> Linked | None:
    row = database.execute(
        "SELECT bgg_id, answer, cover FROM bgg_games WHERE game_id = ?", (game_id,)
    ).fetchone()
    if row is None:
        return None
    try:
        game = bgg.read_game(row["answer"])
    except bgg.BggError:
        game = None
    if game is None:
        return None
    return Linked(row["bgg_id"], game, row["cover"])


def covers(database: sqlite3.Connection) -> dict[int, str]:
    """BGG covers by game, for pages that show many games."""
    rows = database.execute("SELECT game_id, cover FROM bgg_games WHERE cover IS NOT NULL")
    return {row["game_id"]: row["cover"] for row in rows}


def in_use(database: sqlite3.Connection) -> bool:
    return database.execute("SELECT EXISTS (SELECT 1 FROM bgg_games)").fetchone()[0] == 1


def owner(database: sqlite3.Connection, bgg_id: int) -> int | None:
    """The game already linked to this BGG game, if any."""
    row = database.execute("SELECT game_id FROM bgg_games WHERE bgg_id = ?", (bgg_id,)).fetchone()
    return row["game_id"] if row else None


def link(
    database: sqlite3.Connection, covers_dir: Path, client: bgg.Client, game_id: int, bgg_id: int
) -> None:
    """Fetches the BGG game and its cover and stores both for our game, replacing an older link.

    Raises BggError when BGG can't answer; then nothing changes.
    """
    answer, game = client.game(bgg_id)
    picture = None
    if game.image:
        try:
            picture = client.image(game.image)
        except bgg.BggError:
            picture = None  # the data is still useful without a cover
    folder = covers_dir / COVERS
    cover = None
    if picture:
        folder.mkdir(exist_ok=True)
        cover = f"{COVERS}/{bgg_id}{picture[1]}"
        temporary = covers_dir / f"{cover}.part"
        temporary.write_bytes(picture[0])
        temporary.replace(covers_dir / cover)
    with database:
        old = database.execute(
            "SELECT cover FROM bgg_games WHERE game_id = ?", (game_id,)
        ).fetchone()
        database.execute(
            "INSERT INTO bgg_games (game_id, bgg_id, answer, cover) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (game_id) DO UPDATE SET bgg_id = excluded.bgg_id,"
            " answer = excluded.answer, cover = excluded.cover, fetched_at = CURRENT_TIMESTAMP",
            (game_id, bgg_id, answer, cover),
        )
        # Our tags are spelled like BGG's, so its ids can be noted on them
        for tag in game.tags:
            database.execute(
                "UPDATE tags SET bgg_id = ? WHERE name = ? AND bgg_id IS NULL"
                " AND NOT EXISTS (SELECT 1 FROM tags WHERE bgg_id = ?)",
                (tag.id, tag.name, tag.id),
            )
    if old and old["cover"] and old["cover"] != cover:
        _remove(covers_dir, old["cover"])


def unlink(database: sqlite3.Connection, covers_dir: Path, game_id: int) -> None:
    with database:
        row = database.execute(
            "DELETE FROM bgg_games WHERE game_id = ? RETURNING cover", (game_id,)
        ).fetchone()
    if row and row["cover"]:
        _remove(covers_dir, row["cover"])


def forget_cover(covers_dir: Path, cover: str | None) -> None:
    """After a game was deleted (its row goes with it)."""
    if cover:
        _remove(covers_dir, cover)


def _remove(covers_dir: Path, cover: str) -> None:
    path = covers_dir / cover
    if path.parent == covers_dir / COVERS:
        path.unlink(missing_ok=True)


def delete_all(database: sqlite3.Connection, covers_dir: Path) -> int:
    """Removes everything from BGG: stored answers, covers and BGG ids on tags.

    Returns how many games were linked.
    """
    with database:
        count = database.execute("DELETE FROM bgg_games").rowcount
        database.execute("UPDATE tags SET bgg_id = NULL")
    folder = covers_dir / COVERS
    if folder.is_dir():
        for path in folder.iterdir():
            path.unlink()
        folder.rmdir()
    return count


def main() -> None:
    """python -m casa_ludica.bgg_data delete-all: the one command for when BGG ends the license."""
    if sys.argv[1:] != ["delete-all"]:
        sys.exit("Usage: python -m casa_ludica.bgg_data delete-all")
    data = Path(os.environ.get("CASA_LUDICA_DATA", "data"))
    database_path = data / "casa-ludica.db"
    if not database_path.exists():
        sys.exit(f"No database at {database_path}")
    connection = db.connect(database_path)
    try:
        count = delete_all(connection, data / "covers")
    finally:
        connection.close()
    print(f"Deleted the BGG data of {count} games, BGG's covers and BGG's tag ids.")


if __name__ == "__main__":
    main()
