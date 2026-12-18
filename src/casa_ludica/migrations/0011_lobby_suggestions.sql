-- Games people suggest from the game list, in addition to the automatic ones (D52)
CREATE TABLE lobby_suggestions (
    lobby_id     INTEGER NOT NULL REFERENCES lobbies (id) ON DELETE CASCADE,
    game_id      INTEGER NOT NULL REFERENCES games (id) ON DELETE CASCADE,
    profile_id   INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    suggested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (lobby_id, game_id, profile_id)
) STRICT;
