-- Four more features players like or refuse (D128): building something up, investigating,
-- party & humor and teams. Each counts BGG's tags for it. A trait the admin already made under
-- the same slug or German or English name is left as it is: it gets no tags from here.
-- None means the same as another feature or level: deck building stays with cards, "Family"
-- isn't used (it means easy to learn, which complexity says), building differs from planning
-- (how far ahead you think) and teams from cooperative (everyone against the game).
CREATE TEMP TABLE new_features (
    slug TEXT, name_de TEXT, name_en TEXT, description_de TEXT, description_en TEXT, n INTEGER
);
INSERT INTO new_features VALUES
    ('building', 'Aufbau', 'Building',
        'Nach und nach etwas Eigenes aufbauen: eine Stadt, ein Gebiet, ein Netz, eine Auslage'
        || ' oder ein Bild aus Plättchen.',
        'Building up something of your own bit by bit: a city, a territory, a network, a'
        || ' display or a picture of tiles.', 1),
    ('deduction', 'Ermitteln & Schlussfolgern', 'Investigating & deduction',
        'Aus Hinweisen schließen, wer, was oder wo es ist.',
        'Working out from clues who, what or where it is.', 2),
    ('party', 'Party & Humor', 'Party & humor',
        'Lockere, lustige Runden zum Lachen, gern auch in großer Gruppe.',
        'Light, funny rounds to laugh at, big groups welcome.', 3),
    ('teams', 'Teams', 'Teams',
        'In Teams gegeneinander spielen, gemeinsam mit festen Partnern.',
        'Playing in teams against each other, together with set partners.', 4);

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

INSERT INTO tags (name, kind) VALUES
    ('City Building', 'category'), ('Territory Building', 'category'),
    ('Tableau Building', 'mechanic'), ('Network and Route Building', 'mechanic'),
    ('Tile Placement', 'mechanic'), ('Deduction', 'category'), ('Party Game', 'category'),
    ('Humor', 'category'), ('Team-Based Game', 'mechanic')
    ON CONFLICT (name) DO NOTHING;
WITH pairs (slug, tag, is_primary) AS (VALUES
    ('building', 'City Building', 1), ('building', 'Territory Building', 0),
    ('building', 'Tableau Building', 0), ('building', 'Network and Route Building', 0),
    ('building', 'Tile Placement', 0),
    ('deduction', 'Deduction', 1),
    ('party', 'Party Game', 1), ('party', 'Humor', 0),
    ('teams', 'Team-Based Game', 1)
)
INSERT OR IGNORE INTO feature_tags (trait_id, tag_id, is_primary)
    SELECT traits.id, tags.id, pairs.is_primary
    FROM pairs
    JOIN new_features ON new_features.slug = pairs.slug
    JOIN traits ON traits.slug = pairs.slug
    JOIN tags ON tags.name = pairs.tag;

DROP TABLE new_features;
