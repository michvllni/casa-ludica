-- Where a game's data came from (phase 3). BGDB ids never change; slugs are for links.
ALTER TABLE games ADD COLUMN bgdb_id TEXT;
ALTER TABLE games ADD COLUMN bgdb_slug TEXT;
CREATE INDEX games_bgdb ON games (bgdb_id);

-- Barcodes confirmed by the admin, as EAN-13 (a UPC-A gets a leading 0)
CREATE TABLE barcodes (
    ean     TEXT PRIMARY KEY CHECK (length(ean) = 13 AND ean NOT GLOB '*[^0-9]*'),
    game_id INTEGER NOT NULL REFERENCES games (id) ON DELETE CASCADE
) STRICT;
CREATE INDEX barcodes_game ON barcodes (game_id);
