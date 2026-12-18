-- Direct conflict and theme are no longer levels but features from tags (D85): game boxes
-- don't rate them, while BGG's tags say them plainly
UPDATE traits SET kind = 'feature',
    description_de = 'Andere angreifen oder ihnen etwas wegnehmen.',
    description_en = 'Attacking others or taking things from them.'
    WHERE slug = 'conflict';
UPDATE traits SET kind = 'feature',
    description_de = 'In eine Welt oder Geschichte eintauchen.',
    description_en = 'Getting drawn into a world or story.'
    WHERE slug = 'theme';

-- "Thematic" is BGG's name for such games; it isn't a BGG tag, so the admin (or the API) sets it
INSERT INTO tags (name, kind) VALUES
    ('Take That', 'mechanic'), ('Player Elimination', 'mechanic'), ('Fighting', 'category'),
    ('Thematic', 'category'), ('Storytelling', 'mechanic'),
    ('Narrative Choice / Paragraph', 'mechanic'), ('Adventure', 'category')
    ON CONFLICT (name) DO NOTHING;
WITH pairs (slug, tag, is_primary) AS (VALUES
    ('conflict', 'Take That', 1), ('conflict', 'Player Elimination', 0),
    ('conflict', 'Fighting', 0),
    ('theme', 'Thematic', 1), ('theme', 'Storytelling', 0),
    ('theme', 'Narrative Choice / Paragraph', 0), ('theme', 'Adventure', 0)
)
INSERT OR IGNORE INTO feature_tags (trait_id, tag_id, is_primary)
    SELECT traits.id, tags.id, pairs.is_primary
    FROM pairs JOIN traits ON traits.slug = pairs.slug JOIN tags ON tags.name = pairs.tag;

-- A game with much of it (3 or more) gets the main tag
INSERT OR IGNORE INTO game_tags (game_id, tag_id)
    SELECT game_id, tag_id FROM game_traits
    JOIN traits ON traits.id = game_traits.trait_id
    JOIN feature_tags ON feature_tags.trait_id = traits.id AND is_primary
    WHERE traits.slug IN ('conflict', 'theme') AND strength >= 3;
DELETE FROM game_traits
    WHERE trait_id IN (SELECT id FROM traits WHERE slug IN ('conflict', 'theme'));

-- A preferred level becomes a liking: 0 is "no thanks", anything else the score
INSERT OR REPLACE INTO preferences (profile_id, trait_id, score, no_thanks)
    SELECT profile_id, trait_id, level, level = 0
    FROM level_preferences
    WHERE trait_id IN (SELECT id FROM traits WHERE slug IN ('conflict', 'theme'));
DELETE FROM level_preferences
    WHERE trait_id IN (SELECT id FROM traits WHERE slug IN ('conflict', 'theme'));
