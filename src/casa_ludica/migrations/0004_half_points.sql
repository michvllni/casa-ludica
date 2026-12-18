-- Scores are set with a slider in steps of 0.5
CREATE TABLE preferences_new (
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    trait_id   INTEGER NOT NULL REFERENCES traits (id) ON DELETE CASCADE,
    score      REAL NOT NULL CHECK (score BETWEEN 0 AND 5 AND score * 2 = round(score * 2)),
    no_thanks  INTEGER NOT NULL DEFAULT 0 CHECK (no_thanks IN (0, 1)),
    PRIMARY KEY (profile_id, trait_id),
    CHECK (no_thanks = 0 OR score = 0)
) STRICT;

INSERT INTO preferences_new SELECT profile_id, trait_id, score, no_thanks FROM preferences;
DROP TABLE preferences;
ALTER TABLE preferences_new RENAME TO preferences;
