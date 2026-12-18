-- GameUPC (D89): its key can be saved in the admin area like the others
CREATE TABLE api_tokens_new (
    service TEXT PRIMARY KEY CHECK (service IN ('bgdb', 'bgg', 'gameupc')),
    token   TEXT NOT NULL CHECK (length(token) BETWEEN 8 AND 500)
) STRICT;
INSERT INTO api_tokens_new (service, token) SELECT service, token FROM api_tokens;
DROP TABLE api_tokens;
ALTER TABLE api_tokens_new RENAME TO api_tokens;

-- The BGG game a barcode led to through GameUPC, and BGG's covers from GameUPC's suggestion.
-- BGG data like bgg_games: shown only where the game has no photo of its own or BGG link, and
-- deleted with all other BGG data (bgg_data.delete_all)
CREATE TABLE upc_matches (
    game_id   INTEGER PRIMARY KEY REFERENCES games (id) ON DELETE CASCADE,
    bgg_id    INTEGER NOT NULL CHECK (bgg_id > 0),
    -- The barcode it came from; removing that barcode from the game removes the match
    ean       TEXT NOT NULL,
    -- File names in the covers folder (under bgg/), as received
    cover     TEXT,
    thumbnail TEXT
) STRICT;
CREATE INDEX upc_matches_bgg ON upc_matches (bgg_id);
