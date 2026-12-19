-- A player's level is a whole step (D106): -1 no thanks, 1 to 5 the level wanted; no row is
-- "don't care". The slider then has no stop between "no thanks" and "don't care". Half levels
-- round up (2.5 becomes 3).
CREATE TABLE level_preferences_new (
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    trait_id   INTEGER NOT NULL REFERENCES traits (id) ON DELETE CASCADE,
    level      INTEGER NOT NULL CHECK (level = -1 OR level BETWEEN 1 AND 5),
    PRIMARY KEY (profile_id, trait_id)
) STRICT;

INSERT INTO level_preferences_new
SELECT profile_id, trait_id, CAST(round(level) AS INTEGER) FROM level_preferences;
DROP TABLE level_preferences;
ALTER TABLE level_preferences_new RENAME TO level_preferences;
