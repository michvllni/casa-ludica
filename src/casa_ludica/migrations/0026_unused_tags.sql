-- Tags no game has and no feature counts are removed from now on (D113); this clears the ones
-- imports and edits left behind so far.
DELETE FROM tags
WHERE id NOT IN (SELECT tag_id FROM game_tags)
  AND id NOT IN (SELECT tag_id FROM feature_tags);
