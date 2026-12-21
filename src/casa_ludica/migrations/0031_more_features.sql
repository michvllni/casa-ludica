-- Four more features players like or refuse (D126): risk, being knocked out, time pressure and
-- scary themes. Each counts BGG's tags for it. A feature the admin already made under the same
-- German or English name is left as it is. None means the same as another feature or level:
-- risk is a choice to gamble (luck is how much chance decides), time pressure is racing the
-- clock (little waiting is how long you wait for your turn), and being knocked out is no longer
-- part of direct conflict.
WITH new (slug, name_de, name_en, description_de, description_en, n) AS (VALUES
    ('risk', 'Risiko', 'Risk',
        'Selbst entscheiden, ob man weiterzockt oder sichert, was man hat.',
        'Deciding yourself whether to push on or keep what you have.', 1),
    ('elimination', 'Ausscheiden', 'Elimination',
        'Wer verliert, scheidet vor dem Ende aus und schaut zu.',
        'Whoever loses drops out before the end and watches.', 2),
    ('time-pressure', 'Zeitdruck', 'Time pressure',
        'Gegen die Uhr oder um die Wette: wer schneller ist, gewinnt.',
        'Against the clock or racing each other: the faster one wins.', 3),
    ('scary', 'Gruselig', 'Scary',
        'Horror, Monster und Gänsehaut.',
        'Horror, monsters and goosebumps.', 4)
)
INSERT INTO traits (slug, name_de, name_en, position, kind, description_de, description_en)
SELECT new.slug, new.name_de, new.name_en,
    (SELECT max(position) FROM traits) + new.n, 'feature', new.description_de, new.description_en
FROM new
WHERE NOT EXISTS (
    SELECT 1 FROM traits
    WHERE traits.slug = new.slug
       OR lower(traits.name_de) = lower(new.name_de)
       OR lower(traits.name_en) = lower(new.name_en)
);

-- BGG's names; tags that aren't BGG's (Russian roulette) count only where a game has them
INSERT INTO tags (name, kind) VALUES
    ('Push Your Luck', 'mechanic'), ('Player Elimination', 'mechanic'),
    ('Real-Time', 'mechanic'), ('Speed Matching', 'mechanic'),
    ('Horror', 'category')
    ON CONFLICT (name) DO NOTHING;
WITH pairs (slug, tag, is_primary) AS (VALUES
    ('risk', 'Push Your Luck', 1), ('risk', 'Russian roulette', 0),
    ('elimination', 'Player Elimination', 1),
    ('time-pressure', 'Real-Time', 1), ('time-pressure', 'Speed Matching', 0),
    ('scary', 'Horror', 1)
)
INSERT OR IGNORE INTO feature_tags (trait_id, tag_id, is_primary)
    SELECT traits.id, tags.id, pairs.is_primary
    FROM pairs JOIN traits ON traits.slug = pairs.slug JOIN tags ON tags.name = pairs.tag;

-- Being knocked out now has its own feature, so direct conflict no longer counts it twice
DELETE FROM feature_tags
WHERE trait_id = (SELECT id FROM traits WHERE slug = 'conflict')
  AND tag_id = (SELECT id FROM tags WHERE name = 'Player Elimination')
  AND EXISTS (
    SELECT 1 FROM feature_tags JOIN traits ON traits.id = feature_tags.trait_id
    WHERE traits.slug = 'elimination'
      AND feature_tags.tag_id = (SELECT id FROM tags WHERE name = 'Player Elimination')
  );
