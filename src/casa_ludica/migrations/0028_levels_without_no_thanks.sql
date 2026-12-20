-- Levels have no "no thanks" any more (D115): it ruled out nearly every game for someone who
-- only wanted little of it, e.g. little complexity. A saved "no thanks" becomes 1, very little,
-- which keeps what the player meant. Features keep their "no thanks".
CREATE TABLE level_preferences_new (
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    trait_id   INTEGER NOT NULL REFERENCES traits (id) ON DELETE CASCADE,
    level      INTEGER NOT NULL CHECK (level BETWEEN 1 AND 5),
    PRIMARY KEY (profile_id, trait_id)
) STRICT;

INSERT INTO level_preferences_new
SELECT profile_id, trait_id, max(level, 1) FROM level_preferences;
DROP TABLE level_preferences;
ALTER TABLE level_preferences_new RENAME TO level_preferences;
