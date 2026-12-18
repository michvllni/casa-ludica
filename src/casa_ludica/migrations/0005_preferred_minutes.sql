-- Preferred game length in minutes instead of three classes. NULL still means any length;
-- 180 means 180 or more.
ALTER TABLE profiles ADD COLUMN preferred_minutes INTEGER
    CHECK (preferred_minutes BETWEEN 15 AND 180 AND preferred_minutes % 15 = 0);
UPDATE profiles SET preferred_minutes =
    CASE preferred_length WHEN 'short' THEN 30 WHEN 'medium' THEN 75 WHEN 'long' THEN 120 END;
ALTER TABLE profiles DROP COLUMN preferred_length;
