-- Quick guests: made from a lobby, deleted 30 days after they were made unless kept (D14, D58)
ALTER TABLE profiles ADD COLUMN is_guest INTEGER NOT NULL DEFAULT 0 CHECK (is_guest IN (0, 1));
