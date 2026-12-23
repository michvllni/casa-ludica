import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from casa_ludica import db


def test_migrate_creates_schema_and_keeps_data_on_restart(tmp_path):
    path = tmp_path / "new" / "test.db"
    version = db.migrate(path)
    connection = db.connect(path)
    connection.execute("UPDATE traits SET name_en = 'Chance' WHERE slug = 'luck'")
    connection.commit()

    assert db.migrate(path) == version >= 1
    name = connection.execute("SELECT name_en FROM traits WHERE slug = 'luck'").fetchone()[0]
    connection.close()
    assert name == "Chance"


def test_failed_migration_leaves_no_trace(tmp_path):
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_good.sql").write_text("CREATE TABLE good (id INTEGER);")
    (migrations / "0002_bad.sql").write_text("CREATE TABLE half (id INTEGER); NOT SQL;")
    path = tmp_path / "test.db"

    with pytest.raises(sqlite3.Error):
        db.migrate(path, migrations)

    connection = db.connect(path)
    tables = [row["name"] for row in connection.execute("SELECT name FROM sqlite_master")]
    assert db.schema_version(connection) == 1
    connection.close()
    assert tables == ["good"]


def write_migrations(directory, **files):
    directory.mkdir(exist_ok=True)
    for name, sql in files.items():
        (directory / f"{name.removeprefix('m')}.sql").write_text(sql)
    return directory


def test_duplicate_migration_numbers_are_refused(tmp_path):
    migrations = write_migrations(
        tmp_path / "migrations",
        m0001_a="CREATE TABLE a (id INTEGER);",
        m0001_b="CREATE TABLE b (id INTEGER);",
    )
    with pytest.raises(db.MigrationError, match="0001_a.sql and 0001_b.sql"):
        db.migrate(tmp_path / "test.db", migrations)


def test_database_newer_than_the_code_is_refused(tmp_path):
    path = tmp_path / "test.db"
    db.migrate(path)
    connection = db.connect(path)
    connection.execute("PRAGMA user_version = 9999")
    connection.close()
    with pytest.raises(db.MigrationError, match="9999"):
        db.migrate(path)


PARENT_AND_CHILD = """
CREATE TABLE parent (id INTEGER PRIMARY KEY);
CREATE TABLE child (parent_id INTEGER REFERENCES parent (id) ON DELETE CASCADE);
INSERT INTO parent VALUES (1);
INSERT INTO child VALUES (1);
"""


def test_rebuilding_a_table_keeps_rows_that_refer_to_it(tmp_path):
    migrations = write_migrations(
        tmp_path / "migrations",
        m0001_start=PARENT_AND_CHILD,
        m0002_rebuild="""
            CREATE TABLE parent_new (id INTEGER PRIMARY KEY, name TEXT);
            INSERT INTO parent_new (id) SELECT id FROM parent;
            DROP TABLE parent;
            ALTER TABLE parent_new RENAME TO parent;
        """,
    )
    path = tmp_path / "test.db"
    assert db.migrate(path, migrations) == 2
    connection = db.connect(path)
    count = connection.execute("SELECT count(*) FROM child").fetchone()[0]
    connection.close()
    assert count == 1


def test_migration_that_breaks_references_is_rolled_back(tmp_path):
    migrations = write_migrations(
        tmp_path / "migrations", m0001_start=PARENT_AND_CHILD, m0002_bad="DELETE FROM parent;"
    )
    path = tmp_path / "test.db"
    with pytest.raises(db.MigrationError, match="0002_bad.sql"):
        db.migrate(path, migrations)
    connection = db.connect(path)
    count = connection.execute("SELECT count(*) FROM parent").fetchone()[0]
    version = db.schema_version(connection)
    connection.close()
    assert (count, version) == (1, 1)


def test_simultaneous_starts_on_a_new_database(tmp_path):
    for attempt in range(20):
        path = tmp_path / str(attempt) / "test.db"
        with ThreadPoolExecutor(4) as pool:
            versions = list(pool.map(db.migrate, [path] * 4))
        assert len(set(versions)) == 1


@pytest.mark.parametrize("ending", ["COMMIT;", "ROLLBACK;"])
def test_migration_that_ends_its_transaction_is_refused(tmp_path, ending):
    migrations = write_migrations(
        tmp_path / "migrations", m0001_bad=f"CREATE TABLE a (id INTEGER); {ending}"
    )
    path = tmp_path / "test.db"
    with pytest.raises(db.MigrationError, match="0001_bad.sql"):
        db.migrate(path, migrations)
    connection = db.connect(path)
    version = db.schema_version(connection)
    connection.close()
    assert version == 0


def test_every_trait_is_explained_in_both_languages(tmp_path):
    path = tmp_path / "test.db"
    db.migrate(path)
    connection = db.connect(path)
    missing = connection.execute(
        "SELECT slug FROM traits WHERE description_de = '' OR description_en = ''"
    ).fetchall()
    connection.close()
    assert missing == []


def test_half_points_migration_keeps_saved_preferences(tmp_path):
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("000[1-3]*.sql"):
        (before / file.name).write_text(file.read_text())
    path = tmp_path / "test.db"
    db.migrate(path, before)
    connection = db.connect(path)
    connection.execute("INSERT INTO profiles (id, name, name_key) VALUES (1, 'Bo', 'bo')")
    connection.execute("INSERT INTO preferences VALUES (1, 3, 4, 0), (1, 4, 0, 1)")
    connection.commit()
    connection.close()

    db.migrate(path)
    connection = db.connect(path)
    rows = [tuple(row) for row in connection.execute("SELECT * FROM preferences")]
    connection.close()
    assert rows == [(1, 3, 1), (1, 4, -1)]  # 0024: like or no thanks (D105)


def test_minutes_migration_keeps_game_length_and_related_rows(tmp_path):
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("000[1-4]*.sql"):
        (before / file.name).write_text(file.read_text())
    path = tmp_path / "test.db"
    db.migrate(path, before)
    connection = db.connect(path)
    for number, length in enumerate(["short", "medium", "long", None], start=1):
        connection.execute(
            "INSERT INTO profiles (id, name, name_key, preferred_length) VALUES (?, ?, ?, ?)",
            (number, str(number), str(number), length),
        )
    connection.execute("INSERT INTO preferences VALUES (1, 3, 4.5, 0)")
    connection.commit()
    connection.close()

    db.migrate(path)
    connection = db.connect(path)
    rows = connection.execute("SELECT preferred_minutes FROM profiles ORDER BY id").fetchall()
    preferences = connection.execute("SELECT count(*) FROM preferences").fetchone()[0]
    connection.close()
    assert [row[0] for row in rows] == [30, 75, 120, None]
    assert preferences == 1


def test_features_and_levels_migration(tmp_path):
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("000[1-7]*.sql"):
        (before / file.name).write_text(file.read_text())
    path = tmp_path / "test.db"
    db.migrate(path, before)
    connection = db.connect(path)
    traits = dict(connection.execute("SELECT slug, id FROM traits"))
    connection.execute("INSERT INTO profiles (id, name, name_key) VALUES (1, 'Bo', 'bo')")
    connection.executemany(
        "INSERT INTO preferences VALUES (1, ?, ?, ?)",
        [
            (traits["luck"], 4, 0),
            (traits["complexity"], 0, 1),
            (traits["planning"], 0, 0),
            (traits["dice"], 3, 0),
            (traits["cards"], 0, 1),
        ],
    )
    connection.execute(
        "INSERT INTO games (id, title, min_players, max_players, min_minutes, max_minutes)"
        " VALUES (1, 'Catan', 3, 4, 60, 120)"
    )
    connection.executemany(
        "INSERT INTO game_traits VALUES (1, ?, ?)",
        [(traits["dice"], 4), (traits["cards"], 0.5), (traits["complexity"], 2.5)],
    )
    connection.commit()
    connection.close()

    db.migrate(path)
    connection = db.connect(path)
    levels = dict(
        connection.execute(
            "SELECT slug, level FROM level_preferences JOIN traits ON traits.id = trait_id"
        )
    )
    preferences = connection.execute(
        "SELECT slug, choice FROM preferences JOIN traits ON traits.id = trait_id ORDER BY slug"
    ).fetchall()
    tags = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM tags JOIN game_tags ON tag_id = tags.id WHERE game_id = 1"
        )
    ]
    strengths = dict(
        connection.execute(
            "SELECT slug, strength FROM game_traits JOIN traits ON traits.id = trait_id"
        )
    )
    connection.close()
    # 0024: level 0 is no thanks (-1); 0028 (D115): no thanks to a level becomes 1
    assert levels == {"luck": 4, "complexity": 1}
    # 0024 (D105): like or no thanks
    assert [tuple(row) for row in preferences] == [
        ("cards", -1),
        ("dice", 1),
    ]
    assert tags == ["Dice Rolling"]
    assert strengths == {"complexity": 2.5}


def test_conflict_and_theme_become_features(tmp_path):
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("00*.sql"):
        if int(file.name[:4]) <= 18:
            (before / file.name).write_text(file.read_text())
    path = tmp_path / "test.db"
    db.migrate(path, before)
    connection = db.connect(path)
    traits = dict(connection.execute("SELECT slug, id FROM traits"))
    connection.execute("INSERT INTO profiles (id, name, name_key) VALUES (1, 'Bo', 'bo')")
    connection.execute("INSERT INTO profiles (id, name, name_key) VALUES (2, 'Clara', 'clara')")
    connection.executemany(
        "INSERT INTO level_preferences VALUES (?, ?, ?)",
        [
            (1, traits["conflict"], 4),
            (1, traits["theme"], 2.5),
            (2, traits["conflict"], 0),
            (2, traits["luck"], 1),
        ],
    )
    connection.executemany(
        "INSERT INTO games (id, title, min_players, max_players, min_minutes, max_minutes)"
        " VALUES (?, ?, 2, 4, 30, 60)",
        [(1, "Coup"), (2, "Calm")],
    )
    connection.executemany(
        "INSERT INTO game_traits VALUES (?, ?, ?)",
        [
            (1, traits["conflict"], 4),
            (1, traits["theme"], 3),
            (2, traits["conflict"], 1),
            (2, traits["luck"], 2),
        ],
    )
    connection.commit()
    connection.close()

    db.migrate(path)
    connection = db.connect(path)
    kinds = dict(connection.execute("SELECT slug, kind FROM traits"))
    assert kinds["conflict"] == kinds["theme"] == "feature"
    assert kinds["communication"] == "level"
    preferences = connection.execute(
        "SELECT profile_id, slug, choice FROM preferences"
        " JOIN traits ON traits.id = trait_id ORDER BY profile_id, slug"
    ).fetchall()
    assert [tuple(row) for row in preferences] == [
        (1, "conflict", 1),
        (1, "theme", 1),
        (2, "conflict", -1),
    ]
    levels = connection.execute(
        "SELECT profile_id, slug FROM level_preferences JOIN traits ON traits.id = trait_id"
    ).fetchall()
    assert [tuple(row) for row in levels] == [(2, "luck")]
    tags = connection.execute(
        "SELECT game_id, name FROM game_tags JOIN tags ON tags.id = tag_id ORDER BY game_id, name"
    ).fetchall()
    assert [tuple(row) for row in tags] == [(1, "Take That"), (1, "Thematic")]
    left = connection.execute("SELECT game_id, trait_id FROM game_traits").fetchall()
    assert [tuple(row) for row in left] == [(2, traits["luck"])]
    connection.close()


def test_untouched_zero_levels_become_unrated(tmp_path):
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("00*.sql"):
        if int(file.name[:4]) <= 19:
            (before / file.name).write_text(file.read_text())
    path = tmp_path / "test.db"
    db.migrate(path, before)
    connection = db.connect(path)
    traits = dict(connection.execute("SELECT slug, id FROM traits"))
    connection.execute(
        "INSERT INTO games (id, title, min_players, max_players, min_minutes, max_minutes)"
        " VALUES (1, 'Catan', 3, 4, 60, 120)"
    )
    connection.executemany(
        "INSERT INTO game_traits VALUES (1, ?, ?)",
        [(traits["luck"], 0), (traits["complexity"], 1.5), (traits["planning"], 0.5)],
    )
    connection.commit()
    connection.close()
    db.migrate(path)
    connection = db.connect(path)
    left = dict(
        connection.execute(
            "SELECT slug, strength FROM game_traits JOIN traits ON traits.id = trait_id"
        )
    )
    connection.close()
    assert left == {"complexity": 1.5, "planning": 0.5}


def test_features_become_three_choices_and_board_goes(tmp_path):
    """0024 (D105): a score above 0 is a like, "don't care" rows go, and so does board."""
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("00*.sql"):
        if int(file.name[:4]) <= 23:
            (before / file.name).write_text(file.read_text())
    path = tmp_path / "casa.db"
    db.migrate(path, before)
    connection = db.connect(path)
    with connection:
        connection.execute("INSERT INTO profiles (name, name_key) VALUES ('Bo', 'bo')")
        connection.executemany(
            "INSERT INTO preferences (profile_id, trait_id, score, no_thanks)"
            " SELECT 1, id, ?, ? FROM traits WHERE slug = ?",
            [(2.5, 0, "dice"), (0, 1, "cards"), (0, 0, "bluffing"), (4, 0, "board")],
        )
    connection.close()
    db.migrate(path)
    connection = db.connect(path)
    rows = connection.execute(
        "SELECT slug, choice FROM preferences JOIN traits ON traits.id = trait_id ORDER BY slug"
    ).fetchall()
    board = connection.execute("SELECT count(*) FROM traits WHERE slug = 'board'").fetchone()[0]
    tags = connection.execute(
        "SELECT count(*) FROM feature_tags WHERE trait_id NOT IN (SELECT id FROM traits)"
    ).fetchone()[0]
    connection.close()
    assert [tuple(row) for row in rows] == [("cards", -1), ("dice", 1)]
    assert board == 0 and tags == 0


def test_player_levels_become_whole_steps(tmp_path):
    """0025 (D106): half levels round up, no thanks stays -1 (until 0028, D115)."""
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("00*.sql"):
        if int(file.name[:4]) <= 24:
            (before / file.name).write_text(file.read_text())
    upto = tmp_path / "upto"
    upto.mkdir()
    for file in db.MIGRATIONS_DIR.glob("00*.sql"):
        if int(file.name[:4]) <= 25:
            (upto / file.name).write_text(file.read_text())
    path = tmp_path / "casa.db"
    db.migrate(path, before)
    connection = db.connect(path)
    with connection:
        connection.execute("INSERT INTO profiles (name, name_key) VALUES ('Bo', 'bo')")
        connection.executemany(
            "INSERT INTO level_preferences (profile_id, trait_id, level)"
            " SELECT 1, id, ? FROM traits WHERE slug = ?",
            [(-1, "luck"), (0.5, "planning"), (2.5, "complexity"), (4, "fast")],
        )
    connection.close()
    query = (
        "SELECT slug, level, typeof(level) FROM level_preferences"
        " JOIN traits ON traits.id = trait_id ORDER BY slug"
    )
    db.migrate(path, upto)
    connection = db.connect(path)
    rows = connection.execute(query).fetchall()
    connection.close()
    assert [tuple(row) for row in rows] == [
        ("complexity", 3, "integer"),
        ("fast", 4, "integer"),
        ("luck", -1, "integer"),
        ("planning", 1, "integer"),
    ]
    # 0028 (D115): levels have no "no thanks"; it becomes 1, very little
    db.migrate(path)
    connection = db.connect(path)
    rows = connection.execute(query).fetchall()
    connection.close()
    assert ("luck", 1, "integer") in [tuple(row) for row in rows]
    assert len(rows) == 4


def before_0031(tmp_path):
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("00*.sql"):
        if int(file.name[:4]) <= 30:
            (before / file.name).write_text(file.read_text())
    path = tmp_path / "casa.db"
    db.migrate(path, before)
    return path


def feature_tags(connection):
    return {
        slug: sorted(tags.split("|")) if tags else []
        for slug, tags in connection.execute(
            "SELECT slug, group_concat(tags.name, '|') FROM traits"
            " LEFT JOIN feature_tags ON feature_tags.trait_id = traits.id"
            " LEFT JOIN tags ON tags.id = feature_tags.tag_id"
            " WHERE traits.kind = 'feature' GROUP BY slug"
        )
    }


def add_trait(connection, slug, name_de, name_en):
    connection.execute(
        "INSERT INTO traits (slug, name_de, name_en, position, kind, description_de,"
        " description_en) VALUES (?, ?, ?, 99, 'feature', 'x', 'y')",
        (slug, name_de, name_en),
    )


def test_risk_time_pressure_and_scary_join_the_features(tmp_path):
    """0031 (D126) and 0032 (D127): three features with their tags; being knocked out stays
    direct conflict."""
    path = before_0031(tmp_path)
    connection = db.connect(path)
    with connection:
        connection.execute("INSERT INTO tags (name, kind) VALUES ('Russian roulette', 'mechanic')")
        connection.execute("INSERT INTO profiles (id, name, name_key) VALUES (1, 'Bo', 'bo')")
        connection.execute(
            "INSERT INTO preferences (profile_id, trait_id, choice)"
            " SELECT 1, id, -1 FROM traits WHERE slug = 'conflict'"
        )
    connection.close()

    db.migrate(path)
    connection = db.connect(path)
    features = feature_tags(connection)
    main = dict(
        connection.execute(
            "SELECT slug, tags.name FROM feature_tags JOIN traits ON traits.id = trait_id"
            " JOIN tags ON tags.id = tag_id WHERE is_primary = 1"
        )
    )
    preferences = connection.execute(
        "SELECT slug, choice FROM preferences JOIN traits ON traits.id = trait_id"
    ).fetchall()
    positions = [row[0] for row in connection.execute("SELECT position FROM traits")]
    dexterity = connection.execute(
        "SELECT description_en FROM traits WHERE slug = 'dexterity'"
    ).fetchone()[0]
    connection.close()
    assert features["risk"] == ["Push Your Luck", "Russian roulette"]
    assert features["time-pressure"] == ["Real-Time", "Speed Matching"]
    assert features["scary"] == ["Horror"]
    assert "elimination" not in features
    assert features["conflict"] == ["Fighting", "Player Elimination", "Take That"]
    assert main["risk"] == "Push Your Luck" and main["conflict"] == "Take That"
    assert [tuple(row) for row in preferences] == [("conflict", -1)]
    assert len(positions) == len(set(positions))
    assert "quick" not in dexterity


def test_traits_the_admin_made_stay_as_they_are(tmp_path):
    path = before_0031(tmp_path)
    connection = db.connect(path)
    with connection:
        # Same German name, same English name, and the same slug with a main tag of its own
        add_trait(connection, "zeitdruck", "Zeitdruck", "Hurry")
        add_trait(connection, "spooky", "Unheimlich", "Scary")
        add_trait(connection, "risk", "Wagnis", "Gamble")
        connection.execute(
            "INSERT INTO feature_tags (trait_id, tag_id, is_primary)"
            " SELECT traits.id, tags.id, 1 FROM traits, tags"
            " WHERE traits.slug = 'risk' AND tags.name = 'Dice Rolling'"
        )
    connection.close()

    db.migrate(path)
    connection = db.connect(path)
    features = feature_tags(connection)
    slugs = {row[0] for row in connection.execute("SELECT slug FROM traits")}
    connection.close()
    assert "time-pressure" not in slugs and "scary" not in slugs
    assert features["zeitdruck"] == features["spooky"] == []
    assert features["risk"] == ["Dice Rolling"]


def test_an_elimination_feature_the_admin_made_keeps_player_elimination(tmp_path):
    path = before_0031(tmp_path)
    connection = db.connect(path)
    with connection:
        add_trait(connection, "raus", "Rausfliegen", "Knocked out")
        connection.execute(
            "INSERT INTO feature_tags (trait_id, tag_id, is_primary)"
            " SELECT traits.id, tags.id, 1 FROM traits, tags"
            " WHERE traits.slug = 'raus' AND tags.name = 'Player Elimination'"
        )
    connection.close()
    db.migrate(path)
    connection = db.connect(path)
    features = feature_tags(connection)
    connection.close()
    assert features["raus"] == ["Player Elimination"]
    assert "Player Elimination" not in features["conflict"]  # counted once


def test_conflict_gets_its_main_tag_back(tmp_path):
    """An admin who made Player Elimination conflict's main tag finds it main again."""
    path = before_0031(tmp_path)
    connection = db.connect(path)
    with connection:
        connection.execute(
            "UPDATE feature_tags SET is_primary = (tag_id ="
            " (SELECT id FROM tags WHERE name = 'Player Elimination'))"
            " WHERE trait_id = (SELECT id FROM traits WHERE slug = 'conflict')"
        )
    connection.close()
    db.migrate(path)
    connection = db.connect(path)
    main = connection.execute(
        "SELECT tags.name FROM feature_tags JOIN traits ON traits.id = trait_id"
        " JOIN tags ON tags.id = tag_id WHERE slug = 'conflict' AND is_primary = 1"
    ).fetchall()
    connection.close()
    assert [row[0] for row in main] == ["Player Elimination"]


def test_an_ausscheiden_the_admin_made_stays(tmp_path):
    path = before_0031(tmp_path)
    connection = db.connect(path)
    with connection:
        add_trait(connection, "elimination", "Ausscheiden", "Elimination")
    connection.close()
    db.migrate(path)
    connection = db.connect(path)
    kept = connection.execute("SELECT count(*) FROM traits WHERE slug = 'elimination'").fetchone()
    connection.close()
    assert kept[0] == 1


def test_new_databases_start_with_the_three_features(tmp_path):  # and D128's four
    path = tmp_path / "casa.db"
    db.migrate(path)
    connection = db.connect(path)
    slugs = {row[0] for row in connection.execute("SELECT slug FROM traits")}
    real_time = connection.execute(
        "SELECT tags.name FROM feature_tags JOIN traits ON traits.id = trait_id"
        " JOIN tags ON tags.id = tag_id WHERE slug = 'time-pressure' ORDER BY is_primary DESC"
    ).fetchall()
    connection.close()
    assert {"risk", "time-pressure", "scary"} <= slugs and "elimination" not in slugs
    assert [row[0] for row in real_time] == ["Real-Time", "Speed Matching"]


def test_building_deduction_party_and_teams_join_the_features(tmp_path):
    """0033 (D128): four features with their tags; one the admin made keeps its own."""
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("00*.sql"):
        if int(file.name[:4]) <= 30:  # production goes from 30 straight to 33
            (before / file.name).write_text(file.read_text())
    path = tmp_path / "casa.db"
    db.migrate(path, before)
    connection = db.connect(path)
    with connection:
        # Clashes by English name (other case) and by slug; their tags are still made
        add_trait(connection, "mannschaft", "Mannschaft", "TEAMS")
        add_trait(connection, "party", "Feiern", "Celebrate")
        connection.execute("UPDATE traits SET position = 98 WHERE slug = 'party'")
        connection.execute("DELETE FROM tags WHERE name = 'Humor'")
    connection.close()

    db.migrate(path)
    connection = db.connect(path)
    features = feature_tags(connection)
    main = dict(
        connection.execute(
            "SELECT slug, tags.name FROM feature_tags JOIN traits ON traits.id = trait_id"
            " JOIN tags ON tags.id = tag_id WHERE is_primary = 1"
        )
    )
    names = dict(connection.execute("SELECT slug, name_de FROM traits"))
    kinds = dict(connection.execute("SELECT slug, kind FROM traits"))
    humor = connection.execute("SELECT count(*) FROM tags WHERE name = 'Humor'").fetchone()[0]
    positions = [row[0] for row in connection.execute("SELECT position FROM traits")]
    connection.close()
    assert features["building"] == [
        "City Building",
        "Network and Route Building",
        "Tableau Building",
        "Territory Building",
        "Tile Placement",
    ]
    assert features["deduction"] == ["Deduction"]
    assert "teams" not in features and features["mannschaft"] == []
    assert names["party"] == "Feiern" and features["party"] == []
    assert humor == 1
    assert main["building"] == "City Building" and main["deduction"] == "Deduction"
    assert kinds["building"] == kinds["deduction"] == "feature"
    assert names["deduction"] == "Ermitteln & Schlussfolgern"
    # Deck building stays with cards, and "Family" counts for nothing (complexity says it)
    assert "Deck, Bag, and Pool Building" in features["cards"]
    assert not any("Family" in tags for tags in features.values())
    assert len(positions) == len(set(positions))


def test_new_databases_have_party_and_teams(tmp_path):
    path = tmp_path / "casa.db"
    db.migrate(path)
    connection = db.connect(path)
    features = feature_tags(connection)
    connection.close()
    assert features["party"] == ["Humor", "Party Game"]
    assert features["teams"] == ["Team-Based Game"]
    assert "Tile Placement" in features["building"]


def test_must_have_is_a_fourth_answer_and_old_answers_stay(tmp_path):
    """D130: preferences take 2; the answers given before 0034 are kept as they were."""
    before = tmp_path / "before"
    before.mkdir()
    for file in db.MIGRATIONS_DIR.glob("00*.sql"):
        if int(file.name[:4]) <= 33:
            (before / file.name).write_text(file.read_text())
    path = tmp_path / "casa.db"
    db.migrate(path, before)
    connection = db.connect(path)
    with connection:
        profile = connection.execute(
            "INSERT INTO profiles (name, name_key) VALUES ('Anna', 'anna')"
        ).lastrowid
        connection.executemany(
            "INSERT INTO preferences (profile_id, trait_id, choice)"
            " SELECT ?, id, ? FROM traits WHERE slug = ?",
            [(profile, 1, "dice"), (profile, -1, "cards")],
        )
    with pytest.raises(sqlite3.IntegrityError), connection:
        connection.execute(
            "INSERT INTO preferences (profile_id, trait_id, choice)"
            " SELECT ?, id, 2 FROM traits WHERE slug = 'risk'",
            (profile,),
        )
    connection.close()
    db.migrate(path)
    connection = db.connect(path)
    with connection:
        connection.execute(
            "INSERT INTO preferences (profile_id, trait_id, choice)"
            " SELECT ?, id, 2 FROM traits WHERE slug = 'risk'",
            (profile,),
        )
    with pytest.raises(sqlite3.IntegrityError), connection:
        connection.execute(
            "INSERT INTO preferences (profile_id, trait_id, choice)"
            " SELECT ?, id, 3 FROM traits WHERE slug = 'theme'",
            (profile,),
        )
    choices = dict(
        connection.execute(
            "SELECT slug, choice FROM preferences JOIN traits ON traits.id = trait_id"
        ).fetchall()
    )
    connection.execute("DELETE FROM profiles WHERE id = ?", (profile,))
    left = connection.execute("SELECT count(*) FROM preferences").fetchone()[0]
    connection.close()
    assert choices == {"dice": 1, "cards": -1, "risk": 2}
    assert left == 0  # still removed with the profile
