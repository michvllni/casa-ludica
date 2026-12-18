"""Nightly database copies: one a day in backups/ next to the database, the newest 14 kept.

Restore: stop the app, copy a backup over casa-ludica.db, delete casa-ludica.db-wal and
casa-ludica.db-shm if they exist, start the app again. Cover photos are plain files in covers/
and are best backed up together with the whole data folder.
"""

import asyncio
import datetime
import logging
import sqlite3
from contextlib import closing, suppress
from pathlib import Path

KEEP = 14
CHECK_SECONDS = 3600
log = logging.getLogger("uvicorn.error")


def back_up(database: Path, today: datetime.date | None = None) -> Path | None:
    """Writes today's copy unless it exists, then deletes all but the newest KEEP copies.
    Returns the new file, or None if today's copy was already there."""
    folder = database.parent / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / f"{database.stem}-{(today or datetime.date.today()).isoformat()}.db"
    made = None
    if not target.exists():
        partial = target.with_suffix(".partial")
        with (
            closing(sqlite3.connect(database)) as source,
            closing(sqlite3.connect(partial)) as copy,
        ):
            source.backup(copy)
            copy.execute("PRAGMA journal_mode = DELETE")  # a plain file, nothing to carry along
        partial.replace(target)
        made = target
    dated = folder.glob(f"{database.stem}-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].db")
    for old in sorted(dated)[:-KEEP]:
        old.unlink()
    return made


async def keep_backing_up(database: Path) -> None:
    """Checks every hour whether today's copy exists; a failed copy is logged and retried."""
    while True:
        try:
            if made := await asyncio.to_thread(back_up, database):
                log.info("Database backup written: %s", made.name)
        except OSError, sqlite3.Error:
            log.exception("Database backup failed")
        await asyncio.sleep(CHECK_SECONDS)


def lifespan(database: Path):
    """For FastAPI: runs the backups while the app runs."""
    from contextlib import asynccontextmanager  # noqa: PLC0415

    @asynccontextmanager
    async def run(_app):
        task = asyncio.create_task(keep_backing_up(database))
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    return run
