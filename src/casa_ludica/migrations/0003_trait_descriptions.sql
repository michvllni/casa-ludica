-- One short sentence per trait, shown where players rate it
ALTER TABLE traits ADD COLUMN description_de TEXT NOT NULL DEFAULT '';
ALTER TABLE traits ADD COLUMN description_en TEXT NOT NULL DEFAULT '';

UPDATE traits SET description_de = 'Der Zufall entscheidet mit.', description_en = 'Chance helps decide who wins.' WHERE slug = 'luck';
UPDATE traits SET description_de = 'Vorausdenken und Strategien entwickeln.', description_en = 'Thinking ahead and building a strategy.' WHERE slug = 'planning';
UPDATE traits SET description_de = 'Würfeln ist ein wichtiger Teil des Spiels.', description_en = 'Rolling dice is a main part of the game.' WHERE slug = 'dice';
UPDATE traits SET description_de = 'Karten sammeln, ausspielen oder tauschen.', description_en = 'Collecting, playing or trading cards.' WHERE slug = 'cards';
UPDATE traits SET description_de = 'Gespielt wird auf einem Spielbrett.', description_en = 'Played on a game board.' WHERE slug = 'board';
UPDATE traits SET description_de = 'Andere täuschen und ihre Bluffs durchschauen.', description_en = 'Fooling others and seeing through their bluffs.' WHERE slug = 'bluffing';
UPDATE traits SET description_de = 'Alle gewinnen oder verlieren gemeinsam.', description_en = 'Everyone wins or loses together.' WHERE slug = 'cooperative';
UPDATE traits SET description_de = 'Andere angreifen oder ihnen etwas wegnehmen.', description_en = 'Attacking others or taking things from them.' WHERE slug = 'conflict';
UPDATE traits SET description_de = 'Handeln, überreden und Absprachen treffen.', description_en = 'Trading, persuading and making deals.' WHERE slug = 'negotiation';
UPDATE traits SET description_de = 'Wissensfragen beantworten, Begriffe erraten oder Wörter bilden.', description_en = 'Answering trivia, guessing terms or forming words.' WHERE slug = 'word-quiz';
UPDATE traits SET description_de = 'Eine ruhige Hand oder schnelle Reaktionen sind gefragt.', description_en = 'Calls for a steady hand or quick reactions.' WHERE slug = 'dexterity';
UPDATE traits SET description_de = 'In eine Welt oder Geschichte eintauchen.', description_en = 'Getting drawn into a world or story.' WHERE slug = 'theme';
UPDATE traits SET description_de = 'Viele Regeln und knifflige Entscheidungen.', description_en = 'Many rules and tricky decisions.' WHERE slug = 'complexity';
UPDATE traits SET description_de = 'Man ist schnell wieder dran.', description_en = 'It is quickly your turn again.' WHERE slug = 'fast';

-- Clearer names: "Geschichte" could also mean history
UPDATE traits SET name_de = 'Planung & Strategie', name_en = 'Planning & strategy' WHERE slug = 'planning';
UPDATE traits SET name_de = 'Thema & Story' WHERE slug = 'theme';
