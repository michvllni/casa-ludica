-- One key for scripts that feed the catalog through /api/v1 (D83); only its hash is kept
CREATE TABLE api_access (
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    key_hash   TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
