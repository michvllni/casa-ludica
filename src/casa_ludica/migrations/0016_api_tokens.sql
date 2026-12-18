-- API tokens entered in the admin area (D82); they win over the server's settings
CREATE TABLE api_tokens (
    service TEXT PRIMARY KEY CHECK (service IN ('bgdb', 'bgg')),
    token   TEXT NOT NULL CHECK (length(token) BETWEEN 8 AND 500)
) STRICT;
