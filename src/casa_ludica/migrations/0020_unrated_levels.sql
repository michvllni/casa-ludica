-- Until now the game form saved every level, and an untouched one as 0. Such a 0 mostly means
-- "not rated", which the form can now say (D86); the ranking skips levels a game has no value for.
DELETE FROM game_traits
    WHERE strength = 0 AND trait_id IN (SELECT id FROM traits WHERE kind = 'level');
