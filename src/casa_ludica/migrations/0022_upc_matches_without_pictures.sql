-- GameUPC's matches keep only the BGG id: covers come from BGG's own API, under BGG's terms,
-- once the game is linked to BGG (D91). Picture files from 0.7.0 are removed on start.
CREATE TABLE upc_matches_new (
    game_id INTEGER PRIMARY KEY REFERENCES games (id) ON DELETE CASCADE,
    bgg_id  INTEGER NOT NULL CHECK (bgg_id > 0),
    -- The barcode it came from; removing that barcode from the game removes the match
    ean     TEXT NOT NULL
) STRICT;
INSERT INTO upc_matches_new (game_id, bgg_id, ean) SELECT game_id, bgg_id, ean FROM upc_matches;
DROP TABLE upc_matches;
ALTER TABLE upc_matches_new RENAME TO upc_matches;
CREATE INDEX upc_matches_bgg ON upc_matches (bgg_id);
