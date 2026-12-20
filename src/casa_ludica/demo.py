"""Adds sample players and games, to try the app out.

Usage: python -m casa_ludica.demo  (uses CASA_LUDICA_DATA like the app, default "data")
Existing profiles and games with the same name are left alone, so running it twice is harmless.
Trait strengths are rough estimates for trying the ranking, not data from BGG.
"""

import os
import sqlite3
import unicodedata
from pathlib import Path

from casa_ludica import db as database

# title, players, minutes, min age, trait strengths, expansions (same format, without expansions)
GAMES = [
    (
        "Catan",
        (3, 4),
        (60, 120),
        10,
        {
            "luck": 3,
            "dice": 4,
            "negotiation": 5,
            "planning": 3,
            "conflict": 2,
            "complexity": 2.5,
            "fast": 2,
        },
        [("Catan – Ergänzung 5–6 Spieler", (5, 6), (90, 150), 10, {})],
    ),
    (
        "Carcassonne",
        (2, 5),
        (30, 45),
        7,
        {"luck": 3, "planning": 3, "conflict": 2, "complexity": 1.5, "fast": 4},
        [],
    ),
    (
        "Azul",
        (2, 4),
        (30, 45),
        8,
        {"planning": 4, "luck": 1, "conflict": 2, "complexity": 2, "fast": 4},
        [],
    ),
    (
        "Codenames",
        (4, 8),
        (15, 15),
        14,
        {"word-quiz": 5, "cooperative": 3, "complexity": 1, "fast": 3},
        [],
    ),
    (
        "Pandemie",
        (2, 4),
        (45, 45),
        8,
        {"cooperative": 5, "planning": 4, "cards": 3, "theme": 3, "complexity": 2.5},
        [],
    ),
    ("Kniffel", (1, 10), (30, 30), 8, {"luck": 5, "dice": 5, "complexity": 0.5, "fast": 3}, []),
    (
        "The Mind",
        (2, 4),
        (15, 20),
        8,
        {"cooperative": 5, "cards": 4, "complexity": 0.5, "fast": 4},
        [],
    ),
    (
        "Flügelschlag",
        (1, 5),
        (40, 70),
        10,
        {"cards": 4, "planning": 4, "theme": 4, "luck": 2, "complexity": 3},
        [],
    ),
    (
        "Wizard",
        (3, 6),
        (45, 45),
        10,
        {"cards": 5, "luck": 3, "planning": 2, "complexity": 1.5, "fast": 4},
        [],
    ),
    (
        "Coup",
        (2, 6),
        (15, 15),
        13,
        {"bluffing": 5, "cards": 3, "conflict": 5, "complexity": 1, "fast": 5},
        [],
    ),
    ("Jenga", (2, 8), (15, 15), 6, {"dexterity": 5, "fast": 5}, []),
    (
        "Terraforming Mars",
        (1, 5),
        (120, 180),
        12,
        {"planning": 5, "cards": 4, "theme": 3, "complexity": 4},
        [],
    ),
    (
        "Dixit",
        (3, 6),
        (30, 30),
        8,
        {"bluffing": 3, "word-quiz": 2, "cards": 4, "theme": 2, "complexity": 1},
        [],
    ),
    (
        "Zug um Zug",
        (2, 5),
        (30, 60),
        8,
        {
            "cards": 4,
            "planning": 3,
            "luck": 2,
            "conflict": 2,
            "complexity": 1.5,
            "fast": 4,
        },
        [],
    ),
    (
        "Werwölfe von Düsterwald",
        (8, 18),
        (30, 30),
        10,
        {"bluffing": 5, "theme": 3, "conflict": 3, "complexity": 1},
        [],
    ),
    (
        "Spirit Island",
        (1, 4),
        (90, 120),
        13,
        {"cooperative": 5, "planning": 5, "theme": 4, "complexity": 4.5},
        [],
    ),
    (
        "Love Letter",
        (2, 6),
        (20, 20),
        10,
        {"cards": 4, "luck": 3, "bluffing": 3, "complexity": 0.5, "fast": 5},
        [],
    ),
    (
        "Hanabi",
        (2, 5),
        (25, 25),
        8,
        {"cooperative": 5, "cards": 4, "planning": 3, "complexity": 1.5},
        [],
    ),
    ("Splendor", (2, 4), (30, 30), 10, {"cards": 3, "planning": 4, "complexity": 2, "fast": 4}, []),
]

# name, preferred minutes, liked features, "no thanks" features, preferred levels 1 to 5 (D115)
PROFILES = [
    (
        "Anna",
        120,
        {"cooperative"},
        set(),
        {"planning": 5, "theme": 4, "complexity": 4, "luck": 1},
    ),
    (
        "Ben",
        45,
        {"dice", "bluffing", "conflict"},
        set(),
        {"luck": 4, "fast": 4, "complexity": 1},
    ),
    ("Clara", 60, {"cooperative", "word-quiz", "cards"}, {"conflict"}, {}),
    ("David", 90, {"negotiation", "dexterity"}, set(), {"planning": 3}),
    ("Emma", 30, {"cards", "bluffing"}, {"dexterity"}, {"fast": 5, "luck": 3}),
    ("Felix", None, {"theme"}, set(), {}),
]

# Sample games use 0 to 5 for everything; a feature at 3 or more becomes its main BGG tag
# Extra BGG tags, for browsing
EXTRA_TAGS = {
    "Catan": ["Modular Board", "Trading"],
    "Carcassonne": ["Tile Placement", "Area Majority / Influence"],
    "Zug um Zug": ["Network and Route Building", "Set Collection"],
    "Spirit Island": ["Modular Board", "Area Majority / Influence"],
    "Terraforming Mars": ["Tile Placement", "Hand Management"],
    "Azul": ["Tile Placement"],
    "Flügelschlag": ["Hand Management"],
    "Wizard": ["Trick-taking"],
    "Werwölfe von Düsterwald": ["Hidden Roles"],
    "Coup": ["Take That"],
    "Kniffel": ["Push Your Luck"],
}


def add_game(  # noqa: PLR0913
    db: sqlite3.Connection,
    traits: dict[str, int],
    features: dict[str, int],
    title: str,
    players: tuple[int, int],
    minutes: tuple[int, int],
    age: int,
    strengths: dict[str, float],
    base: int | None = None,
) -> int | None:
    if db.execute("SELECT 1 FROM games WHERE title = ?", (title,)).fetchone():
        print(f"skipped game {title} (exists)")
        return None
    game_id = db.execute(
        "INSERT INTO games (title, min_players, max_players, min_minutes, max_minutes, min_age,"
        " base_game_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (title, *players, *minutes, age, base),
    ).lastrowid
    db.executemany(
        "INSERT INTO game_traits (game_id, trait_id, strength) VALUES (?, ?, ?)",
        [
            (game_id, traits[slug], value)
            for slug, value in strengths.items()
            if slug not in features and slug in traits
        ],
    )
    db.executemany(
        "INSERT INTO game_tags (game_id, tag_id) VALUES (?, ?)",
        [(game_id, features[s]) for s, value in strengths.items() if s in features and value >= 3],
    )
    # Tags nobody uses are removed (D113), so the demo makes the ones it needs
    db.executemany(
        "INSERT INTO tags (name, kind) VALUES (?, 'mechanic') ON CONFLICT (name) DO NOTHING",
        [(name,) for name in EXTRA_TAGS.get(title, [])],
    )
    db.executemany(
        "INSERT OR IGNORE INTO game_tags (game_id, tag_id) SELECT ?, id FROM tags WHERE name = ?",
        [(game_id, name) for name in EXTRA_TAGS.get(title, [])],
    )
    print(f"added game {title}")
    return game_id


def seed(path: Path) -> None:
    database.migrate(path)
    db = database.connect(path)
    traits = dict(db.execute("SELECT slug, id FROM traits"))
    # feature slug -> its main tag
    features = dict(
        db.execute(
            "SELECT slug, tag_id FROM feature_tags JOIN traits ON traits.id = trait_id"
            " WHERE is_primary"
        )
    )
    db.execute("BEGIN IMMEDIATE")
    for title, players, minutes, age, strengths, expansions in GAMES:
        base = add_game(db, traits, features, title, players, minutes, age, strengths)
        for expansion in expansions if base else []:
            add_game(db, traits, features, *expansion, base=base)
    for name, minutes, liked, no_thanks, levels in PROFILES:
        key = unicodedata.normalize("NFC", name.casefold())
        if db.execute("SELECT 1 FROM profiles WHERE name_key = ?", (key,)).fetchone():
            print(f"skipped profile {name} (exists)")
            continue
        profile_id = db.execute(
            "INSERT INTO profiles (name, name_key, preferred_minutes) VALUES (?, ?, ?)",
            (name, key, minutes),
        ).lastrowid
        rows = [(profile_id, traits[s], 1) for s in liked if s in traits]
        rows += [(profile_id, traits[s], -1) for s in no_thanks if s in traits]
        db.executemany(
            "INSERT INTO preferences (profile_id, trait_id, choice) VALUES (?, ?, ?)",
            rows,
        )
        db.executemany(
            "INSERT INTO level_preferences (profile_id, trait_id, level) VALUES (?, ?, ?)",
            [(profile_id, traits[s], level) for s, level in levels.items() if s in traits],
        )
        print(f"added profile {name}")
    db.execute("COMMIT")


if __name__ == "__main__":
    seed(Path(os.environ.get("CASA_LUDICA_DATA", "data")) / "casa-ludica.db")
