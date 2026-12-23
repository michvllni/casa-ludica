-- "Unbedingt" / must have (D130): 2 likes a feature so much that a game without it loses points.
-- SQLite can't change a CHECK, so the table is made again with the answers kept.
CREATE TABLE preferences_new (
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    trait_id   INTEGER NOT NULL REFERENCES traits (id) ON DELETE CASCADE,
    choice     INTEGER NOT NULL CHECK (choice IN (-1, 0, 1, 2)),
    PRIMARY KEY (profile_id, trait_id)
) STRICT;

INSERT INTO preferences_new SELECT profile_id, trait_id, choice FROM preferences;
DROP TABLE preferences;
ALTER TABLE preferences_new RENAME TO preferences;
