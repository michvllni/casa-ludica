CREATE TABLE games (
    id             INTEGER PRIMARY KEY,
    title          TEXT NOT NULL,
    min_players    INTEGER NOT NULL CHECK (min_players >= 1),
    max_players    INTEGER NOT NULL,
    min_minutes    INTEGER NOT NULL CHECK (min_minutes >= 1),
    max_minutes    INTEGER NOT NULL,
    min_age        INTEGER NOT NULL DEFAULT 0 CHECK (min_age >= 0),
    description_de TEXT NOT NULL DEFAULT '',
    description_en TEXT NOT NULL DEFAULT '',
    -- File name in the covers folder
    cover          TEXT,
    -- Set for expansions; they are never suggested on their own
    base_game_id   INTEGER REFERENCES games (id) ON DELETE RESTRICT,
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (min_players <= max_players),
    CHECK (min_minutes <= max_minutes),
    CHECK (base_game_id <> id)
) STRICT;

CREATE INDEX games_base ON games (base_game_id);

-- How strongly a game has a trait. A missing row means 0.
CREATE TABLE game_traits (
    game_id  INTEGER NOT NULL REFERENCES games (id) ON DELETE CASCADE,
    trait_id INTEGER NOT NULL REFERENCES traits (id) ON DELETE CASCADE,
    strength REAL NOT NULL CHECK (strength BETWEEN 0 AND 5 AND strength * 2 = round(strength * 2)),
    PRIMARY KEY (game_id, trait_id)
) STRICT;

CREATE TABLE admin_sessions (
    token_hash TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

-- Used only when no admin password is configured from outside
CREATE TABLE admin_password (
    id            INTEGER PRIMARY KEY CHECK (id = 1),
    password_hash TEXT NOT NULL
) STRICT;
