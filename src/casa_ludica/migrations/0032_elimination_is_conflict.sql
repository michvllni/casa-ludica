-- Being knocked out is direct conflict after all (D127): the feature Ausscheiden that 0031 made
-- goes (recognised by its exact text, so one the admin made stays), and Player Elimination
-- counts for direct conflict again, unless another feature counts it. Migrations run with
-- foreign keys off, so every row that points at the feature is deleted here.
-- An admin who had taken Player Elimination off direct conflict before 0031 gets it back;
-- nothing recorded that choice.
CREATE TEMP TABLE gone AS
    SELECT id FROM traits
    WHERE slug = 'elimination' AND name_de = 'Ausscheiden' AND kind = 'feature'
      AND description_en = 'You can be knocked out before the end and then have to watch.';
DELETE FROM preferences WHERE trait_id IN (SELECT id FROM gone);
DELETE FROM level_preferences WHERE trait_id IN (SELECT id FROM gone);
DELETE FROM game_traits WHERE trait_id IN (SELECT id FROM gone);
DELETE FROM feature_tags WHERE trait_id IN (SELECT id FROM gone);
DELETE FROM traits WHERE id IN (SELECT id FROM gone);
DROP TABLE gone;

-- The main tag again too, if direct conflict was left without one
INSERT OR IGNORE INTO feature_tags (trait_id, tag_id, is_primary)
    SELECT traits.id, tags.id,
        NOT EXISTS (
            SELECT 1 FROM feature_tags AS main WHERE main.trait_id = traits.id AND main.is_primary
        )
    FROM traits JOIN tags ON tags.name = 'Player Elimination'
    WHERE traits.slug = 'conflict'
      AND NOT EXISTS (SELECT 1 FROM feature_tags WHERE feature_tags.tag_id = tags.id);
