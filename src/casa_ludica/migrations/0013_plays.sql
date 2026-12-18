-- Game history (D59) and ratings (D60)
CREATE TABLE plays (
    id         INTEGER PRIMARY KEY,
    game_id    INTEGER NOT NULL REFERENCES games (id) ON DELETE CASCADE,
    played_on  TEXT NOT NULL DEFAULT (date('now')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
CREATE INDEX plays_game ON plays (game_id);

-- Who played; stars (1 to 5) once they rated it
CREATE TABLE play_players (
    play_id    INTEGER NOT NULL REFERENCES plays (id) ON DELETE CASCADE,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    stars      INTEGER CHECK (stars BETWEEN 1 AND 5),
    PRIMARY KEY (play_id, profile_id)
) STRICT;
CREATE INDEX play_players_profile ON play_players (profile_id);

-- The play a lobby's result became, so it is only logged once
ALTER TABLE lobbies ADD COLUMN play_id INTEGER REFERENCES plays (id) ON DELETE SET NULL;
