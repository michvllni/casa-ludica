-- Games get tags named like BGG's mechanics and categories, simply present or not (D48).
-- Players still rate a short list of features; each feature stands for a group of tags.
-- Levels (complexity, luck ...) say how much of something a game has (0 to 5); players choose
-- the level they prefer instead of liking or refusing it (D49).
ALTER TABLE traits ADD COLUMN kind TEXT NOT NULL DEFAULT 'feature'
    CHECK (kind IN ('feature', 'level'));
UPDATE traits SET kind = 'level'
    WHERE slug IN ('complexity', 'luck', 'planning', 'fast', 'conflict', 'theme');

CREATE TABLE tags (
    id     INTEGER PRIMARY KEY,
    -- Spelled exactly as on BGG, so an import can match them
    name   TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(name) BETWEEN 1 AND 60),
    kind   TEXT NOT NULL CHECK (kind IN ('mechanic', 'category')),
    -- Filled when an import finds the tag on BGG
    bgg_id INTEGER UNIQUE
) STRICT;

CREATE TABLE game_tags (
    game_id INTEGER NOT NULL REFERENCES games (id) ON DELETE CASCADE,
    tag_id  INTEGER NOT NULL REFERENCES tags (id) ON DELETE CASCADE,
    PRIMARY KEY (game_id, tag_id)
) STRICT;
CREATE INDEX game_tags_tag ON game_tags (tag_id);

-- Which tags give a game a feature; "primary" is the tag existing strengths turn into
CREATE TABLE feature_tags (
    trait_id INTEGER NOT NULL REFERENCES traits (id) ON DELETE CASCADE,
    tag_id   INTEGER NOT NULL REFERENCES tags (id) ON DELETE CASCADE,
    is_primary INTEGER NOT NULL DEFAULT 0 CHECK (is_primary IN (0, 1)),
    PRIMARY KEY (trait_id, tag_id)
) STRICT;

INSERT INTO tags (name, kind) VALUES
    ('Dice Rolling', 'mechanic'),
    ('Card Game', 'category'),
    ('Hand Management', 'mechanic'),
    ('Deck, Bag, and Pool Building', 'mechanic'),
    ('Trick-taking', 'mechanic'),
    ('Grid Movement', 'mechanic'),
    ('Modular Board', 'mechanic'),
    ('Area Majority / Influence', 'mechanic'),
    ('Network and Route Building', 'mechanic'),
    ('Cooperative Game', 'mechanic'),
    ('Bluffing', 'category'),
    ('Hidden Roles', 'mechanic'),
    ('Negotiation', 'category'),
    ('Trading', 'mechanic'),
    ('Word Game', 'category'),
    ('Trivia', 'category'),
    ('Action / Dexterity', 'category'),
    ('Set Collection', 'mechanic'),
    ('Tile Placement', 'mechanic'),
    ('Worker Placement', 'mechanic'),
    ('Push Your Luck', 'mechanic'),
    ('Take That', 'mechanic'),
    ('Party Game', 'category'),
    ('Deduction', 'category'),
    ('Memory', 'category'),
    ('Real-Time', 'mechanic'),
    ('Team-Based Game', 'mechanic'),
    ('Simultaneous Action Selection', 'mechanic');

WITH pairs (slug, tag) AS (VALUES
    ('dice', 'Dice Rolling'),
    ('cards', 'Card Game'), ('cards', 'Hand Management'),
    ('cards', 'Deck, Bag, and Pool Building'), ('cards', 'Trick-taking'),
    ('board', 'Grid Movement'), ('board', 'Modular Board'),
    ('board', 'Area Majority / Influence'), ('board', 'Network and Route Building'),
    ('cooperative', 'Cooperative Game'),
    ('bluffing', 'Bluffing'), ('bluffing', 'Hidden Roles'),
    ('negotiation', 'Negotiation'), ('negotiation', 'Trading'),
    ('word-quiz', 'Word Game'), ('word-quiz', 'Trivia'),
    ('dexterity', 'Action / Dexterity')
)
INSERT INTO feature_tags (trait_id, tag_id, is_primary)
    SELECT traits.id, tags.id, tags.name IN (
        'Dice Rolling', 'Card Game', 'Cooperative Game', 'Bluffing', 'Negotiation', 'Word Game',
        'Action / Dexterity'
    )
    FROM pairs
    JOIN traits ON traits.slug = pairs.slug
    JOIN tags ON tags.name = pairs.tag;

-- A feature that shaped a game (strength 3 or more) becomes its primary tag. Board has none:
-- no single BGG tag means "played on a board", so the admin picks the right one.
INSERT OR IGNORE INTO game_tags (game_id, tag_id)
    SELECT game_id, tag_id FROM game_traits
    JOIN feature_tags USING (trait_id)
    WHERE strength >= 3 AND is_primary;
DELETE FROM game_traits WHERE trait_id IN (SELECT id FROM traits WHERE kind = 'feature');

-- No row means the player doesn't mind
CREATE TABLE level_preferences (
    profile_id INTEGER NOT NULL REFERENCES profiles (id) ON DELETE CASCADE,
    trait_id   INTEGER NOT NULL REFERENCES traits (id) ON DELETE CASCADE,
    level      REAL NOT NULL CHECK (level BETWEEN 0 AND 5 AND level * 2 = round(level * 2)),
    PRIMARY KEY (profile_id, trait_id)
) STRICT;

-- "No thanks" becomes level 0; liking becomes the level (loving luck: lots of luck)
INSERT INTO level_preferences (profile_id, trait_id, level)
    SELECT profile_id, trait_id, CASE WHEN no_thanks THEN 0 ELSE score END
    FROM preferences
    WHERE (no_thanks OR score > 0)
        AND trait_id IN (SELECT id FROM traits WHERE kind = 'level');
DELETE FROM preferences WHERE trait_id IN (SELECT id FROM traits WHERE kind = 'level');

UPDATE traits SET description_de = 'Wie viele Regeln und knifflige Entscheidungen.',
    description_en = 'How many rules and tricky decisions.' WHERE slug = 'complexity';
UPDATE traits SET description_de = 'Wie stark der Zufall mitentscheidet.',
    description_en = 'How much chance decides who wins.' WHERE slug = 'luck';
UPDATE traits SET description_de = 'Wie viel Vorausdenken und Strategie gefragt ist.',
    description_en = 'How much thinking ahead and strategy it takes.' WHERE slug = 'planning';
UPDATE traits SET description_de = 'Wie schnell man wieder dran ist.',
    description_en = 'How quickly it is your turn again.' WHERE slug = 'fast';
UPDATE traits SET description_de = 'Wie oft man andere angreift oder ihnen etwas wegnimmt.',
    description_en = 'How often you attack others or take things from them.' WHERE slug = 'conflict';
UPDATE traits SET description_de = 'Wie sehr man in eine Welt oder Geschichte eintaucht.',
    description_en = 'How much you get drawn into a world or story.' WHERE slug = 'theme';
