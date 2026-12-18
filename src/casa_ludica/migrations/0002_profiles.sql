CREATE TABLE profiles (
    id               INTEGER PRIMARY KEY,
    name             TEXT NOT NULL,
    -- Case-folded name, so "Änne" and "änne" can't both exist
    name_key         TEXT NOT NULL UNIQUE,
    pin_hash         TEXT,
    -- NULL means any length is fine
    preferred_length TEXT CHECK (preferred_length IN ('short', 'medium', 'long')),
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

-- A missing row means the same as score 0: don't care
CREATE TABLE preferences (
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    trait_id   INTEGER NOT NULL REFERENCES traits (id) ON DELETE CASCADE,
    score      INTEGER NOT NULL CHECK (score BETWEEN 0 AND 5),
    no_thanks  INTEGER NOT NULL DEFAULT 0 CHECK (no_thanks IN (0, 1)),
    PRIMARY KEY (profile_id, trait_id),
    CHECK (no_thanks = 0 OR score = 0)
) STRICT;

-- Devices that are using a profile. Only a hash of the cookie is stored.
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE INDEX sessions_profile ON sessions (profile_id);
