-- Being knocked out is direct conflict after all (D127): the feature Ausscheiden from 0031 goes,
-- and Player Elimination counts for direct conflict again. An elimination feature the admin
-- made under another slug or name stays.
DELETE FROM preferences WHERE trait_id IN (
    SELECT id FROM traits WHERE slug = 'elimination' AND name_de = 'Ausscheiden' AND kind = 'feature'
);
DELETE FROM feature_tags WHERE trait_id IN (
    SELECT id FROM traits WHERE slug = 'elimination' AND name_de = 'Ausscheiden' AND kind = 'feature'
);
DELETE FROM traits WHERE slug = 'elimination' AND name_de = 'Ausscheiden' AND kind = 'feature';

INSERT OR IGNORE INTO feature_tags (trait_id, tag_id, is_primary)
    SELECT traits.id, tags.id, 0
    FROM traits JOIN tags ON tags.name = 'Player Elimination'
    WHERE traits.slug = 'conflict'
      AND NOT EXISTS (SELECT 1 FROM feature_tags WHERE feature_tags.tag_id = tags.id);
