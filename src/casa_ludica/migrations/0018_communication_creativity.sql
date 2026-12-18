-- Two more levels, as many game boxes rate them (D84)
INSERT INTO traits (slug, name_de, name_en, position, kind, description_de, description_en)
SELECT 'communication', 'Kommunikation', 'Communication', max(position) + 1, 'level',
    'Wie viel man miteinander redet, erklärt, verhandelt oder sich abspricht.',
    'How much you talk, explain, negotiate or agree on things with each other.'
FROM traits;
INSERT INTO traits (slug, name_de, name_en, position, kind, description_de, description_en)
SELECT 'creativity', 'Kreativität', 'Creativity', max(position) + 1, 'level',
    'Wie viel eigene Ideen gefragt sind: zeichnen, umschreiben, erfinden, darstellen.',
    'How much your own ideas count: drawing, describing, making things up, acting out.'
FROM traits;
