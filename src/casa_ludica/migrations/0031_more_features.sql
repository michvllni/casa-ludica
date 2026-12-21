-- Four more features players like or refuse (D126): risk, being knocked out, time pressure and
-- scary themes. Each counts BGG's tags for it. A trait the admin already made under the same
-- slug or German or English name is left as it is: it gets no tags from here.
-- None means the same as another feature or level: risk is a choice to push on (luck is how
-- much chance decides), time pressure is speed (little waiting is how long you wait for your
-- turn; dexterity is now only a steady hand), and being knocked out leaves direct conflict.
CREATE TEMP TABLE new_features (
    slug TEXT, name_de TEXT, name_en TEXT, description_de TEXT, description_en TEXT, n INTEGER
);
INSERT INTO new_features VALUES
    ('risk', 'Risiko', 'Push your luck',
        'Selbst entscheiden, ob man weitermacht oder sichert, was man hat.',
        'Deciding yourself whether to push on or keep what you have.', 1),
    ('elimination', 'Ausscheiden', 'Elimination',
        'Man kann vor dem Ende ausscheiden und muss dann zuschauen.',
        'You can be knocked out before the end and then have to watch.', 2),
    ('time-pressure', 'Zeitdruck', 'Time pressure',
        'Gegen die Uhr oder um die Wette: Tempo zählt.',
        'Against the clock or racing each other: speed counts.', 3),
    ('scary', 'Gruselig', 'Scary',
        'Horror, Monster und Gänsehaut.',
        'Horror, monsters and goosebumps.', 4);

-- Only the ones that are free to add
DELETE FROM new_features WHERE EXISTS (
    SELECT 1 FROM traits
    WHERE traits.slug = new_features.slug
       OR lower(traits.name_de) = lower(new_features.name_de)
       OR lower(traits.name_en) = lower(new_features.name_en)
);
INSERT INTO traits (slug, name_de, name_en, position, kind, description_de, description_en)
SELECT slug, name_de, name_en, (SELECT max(position) FROM traits) + n, 'feature',
    description_de, description_en
FROM new_features;

-- BGG's names; tags that aren't BGG's (Russian roulette) count only where a game has them
INSERT INTO tags (name, kind) VALUES
    ('Push Your Luck', 'mechanic'), ('Player Elimination', 'mechanic'),
    ('Real-Time', 'mechanic'), ('Speed Matching', 'mechanic'), ('Horror', 'category')
    ON CONFLICT (name) DO NOTHING;
WITH pairs (slug, tag, is_primary) AS (VALUES
    ('risk', 'Push Your Luck', 1), ('risk', 'Russian roulette', 0),
    ('elimination', 'Player Elimination', 1),
    ('time-pressure', 'Real-Time', 1), ('time-pressure', 'Speed Matching', 0),
    ('scary', 'Horror', 1)
)
INSERT OR IGNORE INTO feature_tags (trait_id, tag_id, is_primary)
    SELECT traits.id, tags.id, pairs.is_primary
    FROM pairs
    JOIN new_features ON new_features.slug = pairs.slug
    JOIN traits ON traits.slug = pairs.slug
    JOIN tags ON tags.name = pairs.tag;

-- Being knocked out counts once: direct conflict lets go of it when another feature has it
DELETE FROM feature_tags
WHERE trait_id = (SELECT id FROM traits WHERE slug = 'conflict')
  AND tag_id = (SELECT id FROM tags WHERE name = 'Player Elimination')
  AND EXISTS (
    SELECT 1 FROM feature_tags AS other
    WHERE other.tag_id = (SELECT id FROM tags WHERE name = 'Player Elimination')
      AND other.trait_id IS NOT (SELECT id FROM traits WHERE slug = 'conflict')
  );

-- Whoever refused direct conflict refused being knocked out with it so far; keep that
INSERT OR IGNORE INTO preferences (profile_id, trait_id, choice)
    SELECT preferences.profile_id, traits.id, -1
    FROM preferences
    JOIN traits ON traits.slug = 'elimination'
    JOIN new_features ON new_features.slug = 'elimination'
    WHERE preferences.choice = -1
      AND preferences.trait_id = (SELECT id FROM traits WHERE slug = 'conflict');

-- Quick reactions are time pressure now; dexterity is the steady hand
UPDATE traits SET
    description_de = 'Eine ruhige Hand oder Fingerspitzengefühl ist gefragt.',
    description_en = 'Calls for a steady hand or a deft touch.'
WHERE slug = 'dexterity'
  AND description_de = 'Eine ruhige Hand oder schnelle Reaktionen sind gefragt.';

DROP TABLE new_features;
