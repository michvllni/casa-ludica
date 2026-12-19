-- Features are a choice of three, not a slider (D105): a game has a feature or not, so "I like
-- it", "don't care" and "no thanks" carry all there is. Every like counts the same.
UPDATE preferences SET score = 5 WHERE score > 0 AND no_thanks = 0;
-- Almost every game has a board, so it told games apart too little. Its tag links and answers go
-- with it (migrations run without cascades).
DELETE FROM preferences WHERE trait_id IN (SELECT id FROM traits WHERE slug = 'board');
DELETE FROM level_preferences WHERE trait_id IN (SELECT id FROM traits WHERE slug = 'board');
DELETE FROM feature_tags WHERE trait_id IN (SELECT id FROM traits WHERE slug = 'board');
DELETE FROM game_traits WHERE trait_id IN (SELECT id FROM traits WHERE slug = 'board');
DELETE FROM traits WHERE slug = 'board';
