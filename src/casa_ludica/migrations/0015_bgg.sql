-- Data from BoardGameGeek, kept apart from our own and exactly as received, so that all of it
-- can be deleted at once if BGG ends the license (see PROJECT.md, "BGG rules")
CREATE TABLE bgg_games (
    game_id    INTEGER PRIMARY KEY REFERENCES games (id) ON DELETE CASCADE,
    bgg_id     INTEGER NOT NULL UNIQUE CHECK (bgg_id > 0),
    -- BGG's answer for this game
    answer     TEXT NOT NULL,
    -- File names of BGG's cover and of its small version for lists, in the covers folder (under
    -- bgg/), stored as received
    cover      TEXT,
    thumbnail  TEXT,
    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
