import datetime
import sqlite3
from contextlib import closing

from casa_ludica import backups, db


def test_one_copy_a_day_newest_fourteen_kept(tmp_path):
    database = tmp_path / "casa-ludica.db"
    db.migrate(database)
    with closing(db.connect(database)) as connection, connection:
        connection.execute("INSERT INTO profiles (name, name_key) VALUES ('Anna', 'anna')")
    start = datetime.date(2026, 1, 1)
    for n in range(20):
        assert backups.back_up(database, start + datetime.timedelta(days=n))
    assert backups.back_up(database, start + datetime.timedelta(days=19)) is None
    (tmp_path / "backups" / "casa-ludica-manual.db").write_bytes(b"")
    backups.back_up(database, start + datetime.timedelta(days=20))
    assert (tmp_path / "backups" / "casa-ludica-manual.db").exists()
    (tmp_path / "backups" / "casa-ludica-manual.db").unlink()
    kept = sorted(p.name for p in (tmp_path / "backups").iterdir())
    assert len(kept) == 14
    assert kept[0] == "casa-ludica-2026-01-08.db" and kept[-1] == "casa-ludica-2026-01-21.db"
    # A copy is a complete database that the app can open after a restore
    with closing(sqlite3.connect(tmp_path / "backups" / kept[-1])) as copy:
        assert copy.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    restored = tmp_path / "restore" / "casa-ludica.db"
    restored.parent.mkdir()
    restored.write_bytes((tmp_path / "backups" / kept[-1]).read_bytes())
    db.migrate(restored)
    with closing(sqlite3.connect(restored)) as connection:
        assert connection.execute("SELECT name FROM profiles").fetchall() == [("Anna",)]


def test_backups_run_with_the_app(tmp_path):
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from casa_ludica.app import create_app  # noqa: PLC0415

    with TestClient(create_app(tmp_path)) as client:
        client.get("/healthz")
    assert len(list((tmp_path / "backups").glob("casa-ludica-*.db"))) == 1
