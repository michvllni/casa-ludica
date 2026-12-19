-- Games lent to someone with a profile (D102). A loan stays after the game comes back, so the
-- history can be shown later; a game has at most one open loan.
CREATE TABLE loans (
    id          INTEGER PRIMARY KEY,
    game_id     INTEGER NOT NULL REFERENCES games (id) ON DELETE CASCADE,
    profile_id  INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    lent_on     TEXT NOT NULL DEFAULT (date('now')),
    returned_on TEXT
) STRICT;
CREATE UNIQUE INDEX loans_open ON loans (game_id) WHERE returned_on IS NULL;
CREATE INDEX loans_profile ON loans (profile_id);
