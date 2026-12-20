"""SQLite access and schema migrations.

Migrations are the files migrations/NNNN_name.sql, applied in order. The number of the last applied
one is stored in SQLite's own user_version, so no bookkeeping table is needed.
"""

import fcntl
import sqlite3
from pathlib import Path

from casa_ludica.hidden_text import strip_hidden

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


class MigrationError(Exception):
    pass


def connect(path: Path) -> sqlite3.Connection:
    """Open an existing database. Fails if the file is missing instead of creating an empty one.

    A request may use its connection from several threads, but only one after the other.
    """
    connection = sqlite3.connect(
        f"{path.resolve().as_uri()}?mode=rw", uri=True, timeout=10, check_same_thread=False
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def schema_version(connection: sqlite3.Connection) -> int:
    return connection.execute("PRAGMA user_version").fetchone()[0]


def migrate(path: Path, migrations_dir: Path = MIGRATIONS_DIR) -> int:
    """Create the database if needed, apply pending migrations and return the schema version."""
    migrations = _find_migrations(migrations_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Only one process may migrate at a time; the lock is released when the file is closed
    with path.with_suffix(".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        # autocommit=True: transactions are controlled only by the statements below.
        # Foreign keys stay off, so rebuilding a table doesn't delete rows that refer to it.
        connection = sqlite3.connect(path, timeout=10, autocommit=True)
        # For migrations that clean texts the way the app does (0029, D116)
        connection.create_function("strip_hidden", 1, strip_hidden, deterministic=True)
        try:
            current = schema_version(connection)
            newest = max(migrations, default=0)
            if current > newest:
                raise MigrationError(
                    f"Database has schema {current}, but this version only knows {newest}"
                )
            # Readers don't block the writer; needed once several phones share a lobby
            connection.execute("PRAGMA journal_mode = WAL")
            for version in sorted(v for v in migrations if v > current):
                _apply(connection, version, migrations[version])
            return schema_version(connection)
        finally:
            connection.close()


def _find_migrations(directory: Path) -> dict[int, Path]:
    migrations: dict[int, Path] = {}
    for file in sorted(directory.glob("[0-9]*.sql")):
        version = int(file.name.split("_", 1)[0])
        if version in migrations:
            raise MigrationError(
                f"Same migration number: {migrations[version].name} and {file.name}"
            )
        migrations[version] = file
    return migrations


def _apply(connection: sqlite3.Connection, version: int, file: Path) -> None:
    connection.execute("BEGIN IMMEDIATE")
    try:
        connection.executescript(file.read_text(encoding="utf-8"))
        if not connection.in_transaction:
            raise MigrationError(f"{file.name} must not contain COMMIT or ROLLBACK")
        if connection.execute("PRAGMA foreign_key_check").fetchone():
            raise MigrationError(f"{file.name} leaves rows that refer to missing rows")
        connection.execute(f"PRAGMA user_version = {version}")
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
