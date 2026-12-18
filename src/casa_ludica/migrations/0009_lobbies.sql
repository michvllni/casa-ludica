-- A lobby is one game night's search for a game. It expires 12 hours after opening (D18).
CREATE TABLE lobbies (
    id               INTEGER PRIMARY KEY,
    -- Four letters without I and O, easy to read out and type
    code             TEXT NOT NULL UNIQUE CHECK (length(code) = 4),
    host_id          INTEGER REFERENCES profiles (id) ON DELETE SET NULL,
    -- NULL: as many players as members, at least two
    players          INTEGER CHECK (players BETWEEN 1 AND 99),
    max_minutes      INTEGER CHECK (max_minutes BETWEEN 5 AND 1440),
    youngest         INTEGER CHECK (youngest BETWEEN 0 AND 99),
    max_complexity   REAL CHECK (max_complexity BETWEEN 0 AND 5),
    suggestion_count INTEGER NOT NULL DEFAULT 3 CHECK (suggestion_count BETWEEN 1 AND 20),
    -- voting and done are used from the voting step on
    state            TEXT NOT NULL DEFAULT 'open'
        CHECK (state IN ('open', 'voting', 'done', 'closed')),
    round            INTEGER NOT NULL DEFAULT 0,
    -- Raised on every change, so open pages know when to refresh
    version          INTEGER NOT NULL DEFAULT 0,
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE TABLE lobby_members (
    lobby_id   INTEGER NOT NULL REFERENCES lobbies (id) ON DELETE CASCADE,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    joined_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (lobby_id, profile_id)
) STRICT;
CREATE INDEX lobby_members_profile ON lobby_members (profile_id);
