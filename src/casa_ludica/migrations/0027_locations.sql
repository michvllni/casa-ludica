-- Where a game is kept (D114): a list the admin keeps, and at most one place per game.
-- Deleting a place only takes it off its games.
CREATE TABLE locations (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE
) STRICT;
ALTER TABLE games ADD COLUMN location_id INTEGER REFERENCES locations (id) ON DELETE SET NULL;
CREATE INDEX games_location ON games (location_id);
