-- Removes invisible characters from titles and descriptions (D116): BGDB's texts carried runs
-- of variation selectors after the first word of each paragraph. strip_hidden is the app's own
-- function (hidden_text.py), given to the migration's connection.
UPDATE games SET
    title = strip_hidden(title),
    description_de = strip_hidden(description_de),
    description_en = strip_hidden(description_en)
WHERE title <> strip_hidden(title)
   OR description_de <> strip_hidden(description_de)
   OR description_en <> strip_hidden(description_en);
