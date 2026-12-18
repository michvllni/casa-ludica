-- Voting in a lobby (see "Voting" in PROJECT.md)
ALTER TABLE lobbies ADD COLUMN winner_id INTEGER REFERENCES games (id) ON DELETE SET NULL;
-- How the winner was found: most votes, best after the last round, or no further games left
ALTER TABLE lobbies ADD COLUMN outcome TEXT
    CHECK (outcome IN ('votes', 'last_round', 'no_more_games'));

-- The games of each round, fixed when the round starts so everyone votes on the same ones
CREATE TABLE lobby_options (
    lobby_id INTEGER NOT NULL REFERENCES lobbies (id) ON DELETE CASCADE,
    round    INTEGER NOT NULL,
    game_id  INTEGER NOT NULL REFERENCES games (id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    -- The group score when the round started; breaks ties between votes
    score    REAL NOT NULL,
    PRIMARY KEY (lobby_id, round, game_id)
) STRICT;

-- One vote per person and round; no game means "nothing I want to play"
CREATE TABLE lobby_votes (
    lobby_id   INTEGER NOT NULL REFERENCES lobbies (id) ON DELETE CASCADE,
    round      INTEGER NOT NULL,
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    game_id    INTEGER REFERENCES games (id) ON DELETE CASCADE,
    PRIMARY KEY (lobby_id, round, profile_id)
) STRICT;
