"""BGG data in the database: linking a game, updating it, and deleting all of it.

Nothing from BGG is copied into our own fields. Pages read BGG's values where ours are missing,
so deleting the bgg_games rows and the bgg covers folder removes every trace (see delete_all).
"""

import os
import secrets
import shutil
import sqlite3
import sys
import threading
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from casa_ludica import bgg, db

COVERS = "bgg"  # folder in the covers folder


@dataclass(frozen=True)
class Linked:
    bgg_id: int
    game: bgg.Game
    cover: str | None  # path under the covers folder, such as bgg/13.jpg
    thumbnail: str | None


def linked(database: sqlite3.Connection, game_id: int) -> Linked | None:
    row = database.execute(
        "SELECT bgg_id, answer, cover, thumbnail FROM bgg_games WHERE game_id = ?", (game_id,)
    ).fetchone()
    if row is None:
        return None
    try:
        game = bgg.read_game(row["answer"])
    except bgg.BggError:
        game = None
    if game is None:
        return None
    return Linked(row["bgg_id"], game, row["cover"], row["thumbnail"])


def covers(database: sqlite3.Connection) -> dict[int, str]:
    """BGG's small covers by game, for pages that show many games."""
    rows = database.execute(
        "SELECT game_id, coalesce(thumbnail, cover) AS small FROM bgg_games"
        " WHERE coalesce(thumbnail, cover) IS NOT NULL"
    )
    return {row["game_id"]: row["small"] for row in rows}


BEST_MIN_VOTES = 10  # fewer votes on the best player count say too little
TEXT_HEAVY = 4  # language poll levels from here on: extensive text, or unplayable without it
# (database file, game id) -> ((bgg id, time fetched, answer size), best counts, much text)
_facts: dict[tuple[str, int], tuple[tuple[int, str, int], frozenset[int], bool]] = {}
_facts_lock = threading.Lock()


def ranking_facts(database: sqlite3.Connection) -> dict[int, tuple[frozenset[int], bool]]:
    """For linked games: player counts BGG's community voted best, and whether the game has much
    text. Read answers are kept in memory until a game is updated from BGG."""
    file = database.execute("PRAGMA database_list").fetchone()["file"]
    rows = database.execute(
        "SELECT game_id, bgg_id, fetched_at, length(answer) AS size FROM bgg_games"
    ).fetchall()
    current = {
        (file, row["game_id"]): (row["bgg_id"], row["fetched_at"], row["size"]) for row in rows
    }
    with _facts_lock:
        known = {k: v for k, v in _facts.items() if current.get(k) == v[0]}
    for key, version in current.items():
        if key in known:
            continue
        game_id = key[1]
        found = linked(database, game_id)
        game = found.game if found else None
        best = (
            frozenset(game.best_players)
            if game and game.best_players_votes >= BEST_MIN_VOTES
            else frozenset()
        )
        text = bool(game and game.language_level and game.language_level >= TEXT_HEAVY)
        known[key] = (version, best, text)
    with _facts_lock:
        # Other databases (only in tests) keep their entries
        for key in [k for k in _facts if k[0] == file]:
            del _facts[key]
        _facts.update(known)
    return {key[1]: (best, text) for key, (_, best, text) in known.items()}


def in_use(database: sqlite3.Connection) -> bool:
    return database.execute("SELECT EXISTS (SELECT 1 FROM bgg_games)").fetchone()[0] == 1


def owner(database: sqlite3.Connection, bgg_id: int) -> int | None:
    """The game already linked to this BGG game, if any."""
    row = database.execute("SELECT game_id FROM bgg_games WHERE bgg_id = ?", (bgg_id,)).fetchone()
    return row["game_id"] if row else None


# --- Matches through GameUPC (D89) -----------------------------------------------------------


def known_as(database: sqlite3.Connection, bgg_id: int) -> int | None:
    """The game in the collection that is this BGG game, by link or by a GameUPC match."""
    row = database.execute(
        "SELECT game_id FROM bgg_games WHERE bgg_id = ?"
        " UNION ALL SELECT game_id FROM upc_matches WHERE bgg_id = ? LIMIT 1",
        (bgg_id, bgg_id),
    ).fetchone()
    return row["game_id"] if row else None


def upc_cover(database: sqlite3.Connection, game_id: int) -> str | None:
    row = database.execute(
        "SELECT coalesce(cover, thumbnail) AS cover FROM upc_matches WHERE game_id = ?", (game_id,)
    ).fetchone()
    return row["cover"] if row else None


# "Delete all BGG data" and keeping a match must not overlap, or a match could survive it
_files_lock = threading.Lock()


def save_upc_match(
    database: sqlite3.Connection,
    covers_dir: Path,
    client: bgg.Client,
    game_id: int,
    ean: str,
    bgg_id: int,
    image: str | None,
    thumbnail: str | None,
) -> bool:
    """Notes the BGG game GameUPC matched and stores BGG's covers from its suggestion, replacing
    an older match. When a picture can't be fetched for the same BGG game, the one stored stays.
    False when the game is gone meanwhile; then nothing is kept.
    """
    pictures = {
        "cover": _fetch_picture(client, image),
        "thumbnail": _fetch_picture(client, thumbnail),
    }
    with _files_lock:
        folder = covers_dir / COVERS
        folder.mkdir(exist_ok=True)
        # New names each time, written before the database agrees: a page never points at a
        # file that isn't there, and a refused match removes only its own files
        names: dict[str, str | None] = {}
        for kind, picture in pictures.items():
            if picture is None:
                names[kind] = None
                continue
            token = secrets.token_hex(4)
            suffix = "-small" if kind == "thumbnail" else ""
            names[kind] = f"{COVERS}/upc-{game_id}-{token}{suffix}{picture[1]}"
            (covers_dir / names[kind]).write_bytes(picture[0])
        written = [name for name in names.values() if name]
        try:
            with database:
                database.execute("BEGIN IMMEDIATE")
                if not database.execute("SELECT 1 FROM games WHERE id = ?", (game_id,)).fetchone():
                    raise LookupError
                old = database.execute(
                    "SELECT bgg_id, cover, thumbnail FROM upc_matches WHERE game_id = ?",
                    (game_id,),
                ).fetchone()
                kept = dict(names)
                if old is not None and old["bgg_id"] == bgg_id:
                    for kind in kept:
                        kept[kind] = kept[kind] or old[kind]
                database.execute(
                    "INSERT INTO upc_matches (game_id, bgg_id, ean, cover, thumbnail)"
                    " VALUES (?, ?, ?, ?, ?) ON CONFLICT (game_id) DO UPDATE SET"
                    " bgg_id = excluded.bgg_id, ean = excluded.ean, cover = excluded.cover,"
                    " thumbnail = excluded.thumbnail",
                    (game_id, bgg_id, ean, kept["cover"], kept["thumbnail"]),
                )
        except BaseException as error:
            for name in written:
                _remove(covers_dir, name)
            if isinstance(error, LookupError):
                return False
            raise
        if old is not None:
            for kind in ("cover", "thumbnail"):
                if old[kind] and old[kind] not in kept.values():
                    _remove(covers_dir, old[kind])
    return True


def remove_upc_match(
    database: sqlite3.Connection, covers_dir: Path, game_id: int, ean: str | None = None
) -> None:
    """Forgets a game's match, or only the one from this barcode, with its covers."""
    with _files_lock, database:
        row = database.execute(
            "DELETE FROM upc_matches WHERE game_id = ? AND (? IS NULL OR ean = ?)"
            " RETURNING cover, thumbnail",
            (game_id, ean, ean),
        ).fetchone()
    forget_covers(covers_dir, row)


def _fetch_picture(client: bgg.Client, url: str | None) -> tuple[bytes, str] | None:
    if not url:
        return None
    try:
        return client.image(url)
    except bgg.BggError:
        return None  # the data is still useful without it


def link(
    database: sqlite3.Connection, covers_dir: Path, client: bgg.Client, game_id: int, bgg_id: int
) -> None:
    """Fetches the BGG game and its covers and stores them for our game, replacing an older link.

    Raises BggError when BGG can't answer, or with kind "taken" when another game holds this BGG
    game; then nothing changes.
    """
    answer, game = client.game(bgg_id)
    pictures = {
        "cover": _fetch_picture(client, game.image),
        "thumbnail": _fetch_picture(client, game.thumbnail),
    }
    folder = covers_dir / COVERS
    folder.mkdir(exist_ok=True)
    # Pictures are written under temporary names and take their place only once the database
    # agrees, so a refused link leaves no files and never replaces another game's cover
    names: dict[str, str | None] = {}
    waiting: list[tuple[Path, Path]] = []
    for kind, picture in pictures.items():
        if picture is None:
            names[kind] = None
            continue
        names[kind] = f"{COVERS}/{bgg_id}{'-small' if kind == 'thumbnail' else ''}{picture[1]}"
        temporary = covers_dir / f"{names[kind]}.part"
        temporary.write_bytes(picture[0])
        waiting.append((temporary, covers_dir / names[kind]))
    try:
        with database:
            database.execute("BEGIN IMMEDIATE")
            old = database.execute(
                "SELECT bgg_id, cover, thumbnail FROM bgg_games WHERE game_id = ?", (game_id,)
            ).fetchone()
            other = owner(database, bgg_id)
            if other is not None and other != game_id:
                raise bgg.BggError("taken")
            # When BGG's picture server fails on an update, the pictures already stored stay
            same = old is not None and old["bgg_id"] == bgg_id
            for kind in pictures:
                if names[kind] is None and same:
                    names[kind] = old[kind]
            database.execute(
                "INSERT INTO bgg_games (game_id, bgg_id, answer, cover, thumbnail, fetched_at)"
                " VALUES (?, ?, ?, ?, ?, strftime('%Y-%m-%d %H:%M:%f', 'now'))"
                " ON CONFLICT (game_id) DO UPDATE SET"
                " bgg_id = excluded.bgg_id, answer = excluded.answer, cover = excluded.cover,"
                " thumbnail = excluded.thumbnail,"
                " fetched_at = strftime('%Y-%m-%d %H:%M:%f', 'now')",
                (game_id, bgg_id, answer, names["cover"], names["thumbnail"]),
            )
            # Our tags are spelled like BGG's, so its ids can be noted on them
            for tag in game.tags:
                database.execute(
                    "UPDATE tags SET bgg_id = ? WHERE name = ? AND bgg_id IS NULL"
                    " AND NOT EXISTS (SELECT 1 FROM tags WHERE bgg_id = ?)",
                    (tag.id, tag.name, tag.id),
                )
    except sqlite3.IntegrityError as error:  # another link to this BGG game came first
        for temporary, _ in waiting:
            temporary.unlink(missing_ok=True)
        raise bgg.BggError("taken") from error
    except BaseException:
        for temporary, _ in waiting:
            temporary.unlink(missing_ok=True)
        raise
    for temporary, final in waiting:
        temporary.replace(final)
    if old:
        for kind in pictures:
            if old[kind] and old[kind] not in names.values():
                _remove(covers_dir, old[kind])


def unlink(database: sqlite3.Connection, covers_dir: Path, game_id: int) -> None:
    with database:
        row = database.execute(
            "DELETE FROM bgg_games WHERE game_id = ? RETURNING cover, thumbnail", (game_id,)
        ).fetchone()
    if row:
        forget_covers(covers_dir, row)


def forget_covers(covers_dir: Path, row: sqlite3.Row | None) -> None:
    """Removes a BGG row's pictures, for example after its game was deleted."""
    for name in (row["cover"], row["thumbnail"]) if row else ():
        if name:
            _remove(covers_dir, name)


def _remove(covers_dir: Path, cover: str) -> None:
    path = covers_dir / cover
    if path.parent == covers_dir / COVERS:
        path.unlink(missing_ok=True)


def _has_table(database: sqlite3.Connection, name: str) -> bool:
    found = database.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    return found is not None


def _clear(database: sqlite3.Connection) -> int:
    with database:
        count = database.execute("DELETE FROM bgg_games").rowcount
        database.execute("UPDATE tags SET bgg_id = NULL")
        # BGG ids and BGG's covers that came through GameUPC (D89)
        if _has_table(database, "upc_matches"):
            database.execute("DELETE FROM upc_matches")
        # A key saved in the admin area (D82) would switch BGG on again
        has_tokens = database.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'api_tokens'"
        ).fetchone()
        if has_tokens:
            database.execute("DELETE FROM api_tokens WHERE service = 'bgg'")
    # Deleted rows can linger in the file's free space until it is rewritten
    database.execute("VACUUM")
    return count


def delete_all(database: sqlite3.Connection, covers_dir: Path, backups_dir: Path | None) -> int:
    """Removes everything from BGG: stored answers, covers, BGG ids on tags, also in the backups.

    Returns how many games were linked.
    """
    with _files_lock:
        count = _clear(database)
        folder = covers_dir / COVERS
        if folder.is_dir():
            shutil.rmtree(folder)
    for backup in sorted(backups_dir.glob("*.db")) if backups_dir and backups_dir.is_dir() else []:
        with closing(sqlite3.connect(backup)) as copy:
            copy.row_factory = sqlite3.Row
            has_table = copy.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'bgg_games'"
            ).fetchone()
            if has_table:
                _clear(copy)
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
        count = delete_all(connection, data / "covers", data / "backups")
    finally:
        connection.close()
    print(
        f"Deleted the BGG data of {count} games, BGG's covers, BGG's tag ids and a BGG key saved"
        " in the admin area, also from the backups. Restart the app so it forgets the key, and"
        " remove the key from the server settings too."
    )


if __name__ == "__main__":
    main()
