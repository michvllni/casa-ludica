-- One meaning for every answer (D105): -1 is "no thanks", 0 (or no row) "don't care".
-- Features: a game has one or not, so a player likes it (1), doesn't care or says no thanks;
-- one column instead of a score and a flag. Levels: no thanks, or the level wanted, 0.5 to 5;
-- level 0 ("none at all") becomes no thanks.
-- Almost every game has a board, so that feature told games apart too little. Its answers, tag
-- links and strengths go with it (migrations run without cascades).
DELETE FROM preferences WHERE trait_id IN (SELECT id FROM traits WHERE slug = 'board');
DELETE FROM level_preferences WHERE trait_id IN (SELECT id FROM traits WHERE slug = 'board');
DELETE FROM feature_tags WHERE trait_id IN (SELECT id FROM traits WHERE slug = 'board');
DELETE FROM game_traits WHERE trait_id IN (SELECT id FROM traits WHERE slug = 'board');
DELETE FROM traits WHERE slug = 'board';

CREATE TABLE preferences_new (
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    trait_id   INTEGER NOT NULL REFERENCES traits (id) ON DELETE CASCADE,
    choice     INTEGER NOT NULL CHECK (choice IN (-1, 0, 1)),
    PRIMARY KEY (profile_id, trait_id)
) STRICT;

-- Any score above 0 was a like; "don't care" rows say nothing, so they aren't kept
INSERT INTO preferences_new
SELECT profile_id, trait_id, CASE WHEN no_thanks THEN -1 ELSE 1 END
FROM preferences WHERE no_thanks OR score > 0;
DROP TABLE preferences;
ALTER TABLE preferences_new RENAME TO preferences;

CREATE TABLE level_preferences_new (
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    trait_id   INTEGER NOT NULL REFERENCES traits (id) ON DELETE CASCADE,
    level      REAL NOT NULL
        CHECK (level = -1 OR (level BETWEEN 0.5 AND 5 AND level * 2 = round(level * 2))),
    PRIMARY KEY (profile_id, trait_id)
) STRICT;

INSERT INTO level_preferences_new
SELECT profile_id, trait_id, CASE WHEN level = 0 THEN -1 ELSE level END FROM level_preferences;
DROP TABLE level_preferences;
ALTER TABLE level_preferences_new RENAME TO level_preferences;
