"""Invisible characters leave titles and descriptions (D116)."""

from contextlib import closing

from casa_ludica import db
from casa_ludica.hidden_text import strip_hidden

RUN = "\ufe0d\ufe02\ufe0d\ufe04\ufe0f\ufe08\ufe0e\ufe09\ufe0c"  # as BGDB sent them


def test_hidden_runs_go_and_emoji_keep_their_look():
    assert strip_hidden(f"Pub{RUN} Crawlers\n\n-{RUN} Two") == "Pub Crawlers\n\n- Two"
    assert strip_hidden("I \u2764\ufe0f it") == "I \u2764\ufe0f it"  # red heart
    assert strip_hidden("1\ufe0f\u20e3 first") == "1\ufe0f\u20e3 first"  # keycap
    family = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
    assert strip_hidden(family) == family  # the joiner stays
    assert strip_hidden("a\ufe0fb") == "ab"  # a selector after a letter does nothing
    assert strip_hidden("\u2764\ufe0f\ufe0f") == "\u2764"  # a run is never a style
    for hidden in ("\u200b", "\u2060", "\ufeff", "\u202e", "\u2066", "\U000e0041", "\U000e0100"):
        assert strip_hidden(f"a{hidden}b") == "ab"
    assert strip_hidden("Mörder & Co. – Spiel") == "Mörder & Co. – Spiel"
    assert strip_hidden(None) is None


def test_the_migration_cleans_the_collection(tmp_path):
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("00*.sql"):
        if int(file.name[:4]) <= 28:
            (before / file.name).write_text(file.read_text())
    path = tmp_path / "casa.db"
    db.migrate(path, before)
    with closing(db.connect(path)) as database, database:
        database.execute(
            "INSERT INTO games (title, min_players, max_players, min_minutes, max_minutes,"
            " description_de, description_en) VALUES (?, 2, 4, 20, 30, ?, ?)",
            (f"Azul{RUN}", f"Fliesen{RUN} legen.\n\nSchön{RUN}.", "Lay tiles \u2764\ufe0f"),
        )
    assert db.migrate(path) >= 29
    with closing(db.connect(path)) as database:
        row = database.execute("SELECT title, description_de, description_en FROM games").fetchone()
    assert tuple(row) == ("Azul", "Fliesen legen.\n\nSchön.", "Lay tiles \u2764\ufe0f")
