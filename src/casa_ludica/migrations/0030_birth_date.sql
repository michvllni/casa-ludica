-- A player's date of birth, optional (D124): when suggestions or a lobby have no age limit,
-- the youngest player's age is used. ISO date (2015-12-18) or NULL.
ALTER TABLE profiles ADD COLUMN birth_date TEXT;
