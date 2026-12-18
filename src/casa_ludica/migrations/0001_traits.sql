-- Traits that games have and players rate. The admin can edit this list later.
CREATE TABLE traits (
    id       INTEGER PRIMARY KEY,
    slug     TEXT NOT NULL UNIQUE,
    name_de  TEXT NOT NULL,
    name_en  TEXT NOT NULL,
    position INTEGER NOT NULL
) STRICT;

INSERT INTO traits (slug, name_de, name_en, position) VALUES
    ('luck',        'Glück',                'Luck',            1),
    ('planning',    'Planung',              'Planning',        2),
    ('dice',        'Würfel',               'Dice',            3),
    ('cards',       'Karten',               'Cards',           4),
    ('board',       'Spielbrett',           'Board',           5),
    ('bluffing',    'Bluffen',              'Bluffing',        6),
    ('cooperative', 'Kooperativ',           'Cooperative',     7),
    ('conflict',    'Direkte Konfrontation', 'Direct conflict', 8),
    ('negotiation', 'Verhandeln',           'Negotiation',     9),
    ('word-quiz',   'Wörter & Quiz',        'Words & quiz',    10),
    ('dexterity',   'Geschicklichkeit',     'Dexterity',       11),
    ('theme',       'Thema & Geschichte',   'Theme & story',   12),
    ('complexity',  'Komplexität',          'Complexity',      13),
    ('fast',        'Wenig Wartezeit',      'Little waiting',  14);
