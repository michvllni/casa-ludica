"""Interface texts in German and English."""

from collections.abc import Callable

LANGUAGES = ("de", "en")
DEFAULT_LANGUAGE = "en"

# key: (German, English)
TEXTS: dict[str, tuple[str, str]] = {
    "tagline": (
        "Das richtige Brettspiel für eure Runde heute Abend.",
        "Find the right board game for tonight's group.",
    ),
    "who_are_you": ("Wer bist du?", "Who are you?"),
    "no_profiles": ("Noch keine Profile vorhanden.", "No profiles yet."),
    "protected": ("PIN-geschützt", "PIN protected"),
    "new_profile": ("Neues Profil", "New profile"),
    "create_profile": ("Profil anlegen", "Create profile"),
    "hello": ("Hallo {name}!", "Hello {name}!"),
    "home": ("Startseite", "Home"),
    "my_preferences": ("Meine Vorlieben", "My preferences"),
    "switch_profile": ("Profil wechseln", "Switch profile"),
    "back": ("Zurück", "Back"),
    "name": ("Name", "Name"),
    "pin": ("PIN", "PIN"),
    "pin_optional": ("PIN (optional)", "PIN (optional)"),
    "pin_hint": (
        "4 bis 8 Ziffern. Ohne PIN kann jeder dein Profil öffnen.",
        "4 to 8 digits. Without a PIN, anyone can open your profile.",
    ),
    "enter_pin": ("PIN für {name}", "PIN for {name}"),
    "continue": ("Weiter", "Continue"),
    "features": ("Was im Spiel vorkommt", "What the game has"),
    "tags": ("Mechaniken & Kategorien", "Mechanics & categories"),
    "tags_help": (
        "Wie auf BoardGameGeek. Jeder Haken zählt für die Eigenschaft darüber.",
        "As on BoardGameGeek. Each tick counts for the feature above it.",
    ),
    "other_tags": ("Weitere", "Others"),
    "new_tags": (
        "Neue Tags, einer pro Zeile (Namen genau wie auf BGG)",
        "New tags, one per line (names exactly as on BGG)",
    ),
    "error_tags": (
        "Höchstens 20 neue Tags mit je höchstens 60 Zeichen.",
        "At most 20 new tags, each up to 60 characters.",
    ),
    "too_much": ("{name}: zu viel „{trait}“", "{name}: too much “{trait}”"),
    "too_much_short": ("Zu viel", "Too much"),
    "counts_as": ("Zählt als: {features}", "Counts as: {features}"),
    "levels": ("Wie viel davon", "How much of it"),
    "levels_help": (
        "Wie viel davon soll ein Spiel haben? Ganz links „Mir egal“, dann 1 = sehr wenig bis"
        " 5 = sehr viel. Hat ein Spiel 4 oder mehr zu viel davon, rutscht es in den"
        " Vorschlägen für alle unter den Strich. Bei wenig Wartezeit stört mehr davon nie.",
        "How much of this should a game have? Far left “Don't care”, then 1 = very little up"
        " to 5 = a lot. A game with 4 or more too much moves below the line for everyone."
        " For little waiting, more never hurts.",
    ),
    "preferences_help": (
        "Was magst du in einem Spiel? Bei „Nein danke“ rutschen solche Spiele"
        " in den Vorschlägen für alle weiter nach unten. Bei „Unbedingt“ verlieren"
        " Spiele ohne diese Eigenschaft für dich etwas an Punkten.",
        "What do you like in a game? “No thanks” moves such games"
        " further down the suggestions for everyone. With “Must have”, games without it"
        " lose a few points for you.",
    ),
    "no_thanks": ("Nein danke", "No thanks"),
    "dont_care": ("Mir egal", "Don't care"),
    "length": ("Spiele bis etwa", "Games up to about"),
    "length_hint": (
        "Kürzere Spiele zählen voll, längere immer weniger, je länger sie dauern.",
        "Shorter games count fully, longer ones less the longer they take.",
    ),
    "length_any": ("Egal", "Any"),
    "minutes": ("Min.", "min"),
    "save": ("Speichern", "Save"),
    "saved": ("Gespeichert.", "Saved."),
    "pin_section": ("PIN-Schutz", "PIN protection"),
    "pin_is_set": ("Dein Profil ist mit einer PIN geschützt.", "Your profile has a PIN."),
    "pin_not_set": ("Dein Profil hat keine PIN.", "Your profile has no PIN."),
    "new_pin": ("Neue PIN", "New PIN"),
    "set_pin": ("PIN speichern", "Save PIN"),
    "remove_pin": ("PIN entfernen", "Remove PIN"),
    "language": ("Sprache", "Language"),
    "menu": ("Menü", "Menu"),
    "games": ("Spiele", "Games"),
    "no_games": ("Noch keine Spiele vorhanden.", "No games yet."),
    "add_game": ("Spiel hinzufügen", "Add game"),
    "find_game": ("Spiel hinzufügen", "Add a game"),
    "find_help": (
        "Gib den Barcode von der Schachtel ein oder such den Titel in The Board Game Database"
        " (BGDB). Du prüfst die Angaben, bevor etwas gespeichert wird.",
        "Type the barcode from the box, or search The Board Game Database (BGDB) by title."
        " You check the details before anything is saved.",
    ),
    "search_title": ("Titel", "Title"),
    "barcode": ("Barcode (EAN)", "Barcode (EAN)"),
    "scan_barcode": ("Barcode fotografieren", "Photograph the barcode"),
    "scan_read": ("Foto lesen", "Read the photo"),
    "scan_live": ("Barcode mit der Kamera scannen", "Scan the barcode with the camera"),
    "scan_live_view": ("Kamerabild", "Camera picture"),
    "scan_live_starting": ("Kamera wird geöffnet …", "Opening the camera …"),
    "scan_live_looking": (
        "Halte den Barcode ins Bild. Er wird erkannt, sobald er scharf ist.",
        "Hold the barcode in view. It is read as soon as it is sharp.",
    ),
    # Filled in by the live scan script, so the braces stay
    "scan_live_found": ("Barcode {{code}} erkannt", "Barcode {{code}} found"),
    "scan_live_stop": ("Kamera schließen", "Close the camera"),
    "camera_denied": (
        "Der Zugriff auf die Kamera wurde nicht erlaubt. Fotografier den Barcode stattdessen, oder"
        " tipp die Ziffern ein.",
        "Camera access was not allowed. Photograph the barcode instead, or type the digits.",
    ),
    "camera_failed": (
        "Die Kamera ließ sich nicht öffnen. Fotografier den Barcode stattdessen, oder tipp die"
        " Ziffern ein.",
        "The camera could not be opened. Photograph the barcode instead, or type the digits.",
    ),
    "scan_hint": (
        "Die Kamera öffnet sich. Nimm den Barcode von nah und scharf auf, oder tipp die Ziffern"
        " unten ein.",
        "The camera opens. Take the barcode close up and sharp, or type the digits below.",
    ),
    "scan_reading": ("Barcode wird gelesen …", "Reading the barcode …"),
    "scan_nothing_found": (
        "Auf dem Foto war kein Barcode zu erkennen. Geh näher heran, sorg für gutes Licht und halt"
        " still, oder tipp die Ziffern ein.",
        "No barcode could be read in the photo. Move closer, use good light and hold still, or"
        " type the digits.",
    ),
    "scan_not_a_photo": (
        "Diese Datei lässt sich nicht als Foto öffnen. Nimm ein JPEG-, PNG- oder WebP-Bild.",
        "This file can't be opened as a photo. Use a JPEG, PNG or WebP picture.",
    ),
    "look_up": ("Suchen", "Look up"),
    "add_by_hand": ("Ohne Suche von Hand eingeben", "Enter it by hand instead"),
    "add_this": ("Übernehmen", "Add"),
    "in_collection": ("Schon in der Sammlung", "Already in the collection"),
    "expansion_short": ("Erweiterung", "Expansion"),
    "no_hits": (
        "BGDB kennt kein Spiel mit diesem Namen. Versuch einen anderen Namen oder gib es von"
        " Hand ein.",
        "BGDB knows no game by that name. Try another name, or enter it by hand.",
    ),
    "barcode_known": ("Dieser Barcode gehört zu", "This barcode belongs to"),
    "barcode_unknown": (
        "BGDB kennt diesen Barcode noch nicht. Such das Spiel über den Titel; der Barcode wird"
        " mit dem Spiel gespeichert.",
        "BGDB doesn't know this barcode yet. Search for the game by title; the barcode is saved"
        " with the game.",
    ),
    "barcode_invalid": (
        "Das ist kein gültiger Barcode. Ein EAN hat 13 Ziffern, ein UPC 12. Prüf die Ziffern"
        " noch einmal.",
        "That isn't a valid barcode. An EAN has 13 digits and a UPC 12. Check the digits again.",
    ),
    "barcode_kept": (
        "Der Barcode {ean} wird mit dem Spiel gespeichert.",
        "Barcode {ean} is saved with the game.",
    ),
    "barcode_for_collection": (
        "Oder ist es ein Spiel aus der Sammlung?",
        "Or is it a game from the collection?",
    ),
    "save_barcode": ("Barcode speichern", "Save barcode"),
    "save_barcode_here": ("Barcode hier speichern", "Save the barcode here"),
    "barcodes": ("Barcodes", "Barcodes"),
    "remove_barcode": ("{ean} entfernen", "Remove {ean}"),
    "lookups_left": (
        "Noch {left} von {limit} Spiel-Abrufen bei BGDB diese Woche.",
        "{left} of {limit} BGDB game lookups left this week.",
    ),
    "already_imported": (
        "Dieses Spiel ist schon in der Sammlung:",
        "This game is already in the collection:",
    ),
    "imported_check": (
        "Aus BGDB übernommen. Prüf die Angaben, stell „Wie viel davon“ ein und speichere dann.",
        "Filled in from BGDB. Check the details, set “How much of it”, then save.",
    ),
    "title_choices_hint": (
        "BGDB kennt weitere Namen; tipp ins Feld, um einen auszuwählen.",
        "BGDB knows other names too; type in the field to pick one.",
    ),
    "bgdb_limit": (
        "BGDB nimmt gerade keine Anfragen mehr an. Versuch es später noch einmal oder gib das"
        " Spiel von Hand ein.",
        "BGDB isn't taking more requests right now. Try again later, or enter the game by hand.",
    ),
    "bgdb_limit_minutes": (
        "BGDB nimmt gerade keine Anfragen mehr an. Versuch es in {count} Minuten noch einmal"
        " oder gib das Spiel von Hand ein.",
        "BGDB isn't taking more requests right now. Try again in {count} minutes, or enter the"
        " game by hand.",
    ),
    "bgdb_limit_hours": (
        "BGDB nimmt gerade keine Anfragen mehr an. Versuch es in {count} Stunden noch einmal"
        " oder gib das Spiel von Hand ein.",
        "BGDB isn't taking more requests right now. Try again in {count} hours, or enter the"
        " game by hand.",
    ),
    "bgdb_limit_days": (
        "Die Spiel-Abrufe bei BGDB für diese Woche sind aufgebraucht. Versuch es in {count}"
        " Tagen noch einmal oder gib das Spiel von Hand ein.",
        "This week's BGDB game lookups are used up. Try again in {count} days, or enter the"
        " game by hand.",
    ),
    "expansion": ("Erweiterung", "Expansion"),
    "bgg_data": ("Daten von BoardGameGeek", "Data from BoardGameGeek"),
    "bgg_some_data": (
        "Manche Cover und Angaben stammen von BoardGameGeek.",
        "Some covers and details come from BoardGameGeek.",
    ),
    "bgg_find": ("Auf BoardGameGeek suchen", "Find on BoardGameGeek"),
    "credit_bgdb": ("Spieldaten von", "Game data powered by"),
    "credit_gameupc": ("Barcodes über", "Barcodes powered by"),
    "bgg_find_help": (
        "Verknüpf „{title}“ mit dem passenden Spiel auf BoardGameGeek (BGG). Dann zeigt Casa Ludica"
        " BGGs Cover, wo du kein eigenes Foto hast, und Angaben wie die beste Spielerzahl. Deine"
        " eigenen Angaben ändern sich dadurch nicht.",
        "Link “{title}” to the matching game on BoardGameGeek (BGG). Casa Ludica then shows BGG's"
        " cover where you have no photo of your own, and details such as the best player count."
        " Your own details don't change.",
    ),
    "bgg_open": ("auf BGG ansehen", "view on BGG"),
    "required_fields": ("Pflichtfeld", "Required"),
    "not_saved": ("Nicht gespeichert. Bitte prüfe:", "Not saved. Please check:"),
    "check_missing": ("{label}: bitte ausfüllen", "{label}: please fill in"),
    "check_too_small": ("{label}: mindestens {min}", "{label}: at least {min}"),
    "check_too_large": ("{label}: höchstens {max}", "{label}: at most {max}"),
    "check_whole": ("{label}: bitte eine ganze Zahl", "{label}: please enter a whole number"),
    "check_too_long": ("{label}: höchstens {max} Zeichen", "{label}: at most {max} characters"),
    "check_order": (
        "{high} darf nicht kleiner sein als {low}",
        "{high} can't be less than {low}",
    ),
    "busy_searching": ("Suche läuft …", "Searching…"),
    "busy_loading": ("Wird geladen …", "Loading…"),
    "busy_saving": ("Wird gespeichert …", "Saving…"),
    "busy_cover": ("Cover wird gesucht …", "Looking for a cover…"),
    "bgg_exact_hint": (
        'In Anführungszeichen („Wave“ oder "Wave") findest du genau diesen Titel.',
        'In quotes ("Wave") you find exactly that title.',
    ),
    "bgg_more": ("Weitere Treffer", "More results"),
    "bgg_fewer": ("Vorherige Treffer", "Previous results"),
    "bgg_link": ("Verknüpfen", "Link"),
    "bgg_link_this": ("Mit {title} verknüpfen", "Link to {title}"),
    "bgg_linked_now": ("Verknüpft", "Linked"),
    "bgg_taken_short": (
        "Schon mit einem anderen Spiel verknüpft",
        "Already linked to another game",
    ),
    "bgg_nothing_found": (
        "BGG kennt kein Spiel mit diesem Titel. Versuch den Originaltitel.",
        "BGG knows no game by this title. Try the original title.",
    ),
    "bgg_not_linked": (
        "Nicht mit BoardGameGeek verknüpft.",
        "Not linked to BoardGameGeek.",
    ),
    "bgg_linked_to": ("Verknüpft mit", "Linked to"),
    "bgg_refresh": ("Von BGG aktualisieren", "Update from BGG"),
    "bgg_other": ("Anderes Spiel wählen", "Choose another game"),
    "bgg_unlink": ("Verknüpfung lösen", "Unlink"),
    "bgg_cover_note": (
        "Cover von BoardGameGeek. Es wird nicht bearbeitet; mit einem eigenen Foto ersetzt du es.",
        "Cover from BoardGameGeek. It isn't edited; an own photo replaces it.",
    ),
    # {exact} is BGG's average, {value} rounded to the half points used here
    "bgg_weight": (
        "Komplexität auf BGG: {value} von 5 ({exact}, {count} Stimmen)",
        "Complexity on BGG: {value} of 5 ({exact}, {count} votes)",
    ),
    "bgg_players": ("Spielerzahl auf BGG: {range}", "Players on BGG: {range}"),
    "bgg_minutes": ("Spieldauer auf BGG: {range} Minuten", "Playing time on BGG: {range} minutes"),
    "bgg_age": ("Ab {age} Jahren (laut BGG)", "Ages {age} and up (according to BGG)"),
    "bgg_best": (
        "Am besten mit {players} Personen, sagt die BGG-Community ({count} Stimmen)",
        "Best with {players} players, says the BGG community ({count} votes)",
    ),
    "bgg_language": (
        "Sprachabhängigkeit laut BGG-Community: {level} ({count} Stimmen)",
        "Language dependence, says the BGG community: {level} ({count} votes)",
    ),
    "bgg_best_now": (
        "Laut BGG-Community am besten mit genau so vielen Personen",
        "Best with exactly this many players, says the BGG community",
    ),
    "bgg_text_heavy": (
        "Viel Text im Spiel (laut BGG): Alle sollten die Sprache eures Exemplars lesen können.",
        "Lots of text in the game (according to BGG): everyone should read the language of your"
        " copy.",
    ),
    "language_level_1": ("kein Text im Spiel nötig", "no in-game text needed"),
    "language_level_2": ("wenig Text, leicht zu merken", "some text, easy to memorise"),
    "language_level_3": ("mittlerer Textanteil", "moderate in-game text"),
    "language_level_4": ("viel Text im Spiel", "extensive use of text"),
    "language_level_5": ("ohne die Sprache unspielbar", "unplayable in another language"),
    "bgg_limit_minutes": (
        "BGG nimmt gerade keine Anfragen an. Versuch es in {count} Minuten noch einmal.",
        "BGG isn't taking requests right now. Try again in {count} minutes.",
    ),
    "bgg_limit": (
        "BGG nimmt gerade keine Anfragen an. Versuch es später noch einmal.",
        "BGG isn't taking requests right now. Try again later.",
    ),
    "bgg_busy": (
        "BGG bereitet die Antwort noch vor. Versuch es in einer Minute noch einmal.",
        "BGG is still preparing the answer. Try again in a minute.",
    ),
    "bgg_unavailable": (
        "BGG ist gerade nicht erreichbar. Versuch es später noch einmal.",
        "BGG can't be reached right now. Try again later.",
    ),
    "bgg_not_found": (
        "BGG hat dieses Spiel nicht. Such es noch einmal.",
        "BGG doesn't have this game. Search again.",
    ),
    "bgg_taken": (
        "Dieses BGG-Spiel ist schon mit einem anderen Spiel der Sammlung verknüpft.",
        "This BGG game is already linked to another game in the collection.",
    ),
    "bgdb_unavailable": (
        "BGDB ist gerade nicht erreichbar. Versuch es später noch einmal oder gib das Spiel von"
        " Hand ein.",
        "BGDB can't be reached right now. Try again later, or enter the game by hand.",
    ),
    "bgdb_not_found": (
        "BGDB hat dieses Spiel nicht mehr. Such es noch einmal oder gib es von Hand ein.",
        "BGDB doesn't have this game any more. Search again, or enter it by hand.",
    ),
    "edit": ("Bearbeiten", "Edit"),
    "delete": ("Löschen", "Delete"),
    "cancel": ("Abbrechen", "Cancel"),
    "players": ("{range} Personen", "{range} players"),
    "one_player": ("1 Person", "1 player"),
    "duration": ("{range} Min.", "{range} min"),
    "age": ("ab {age} Jahren", "age {age}+"),
    "expansions": ("Erweiterungen", "Expansions"),
    "expansion_for": ("Erweiterung für {title}", "Expansion for {title}"),
    "properties": ("Eigenschaften", "Properties"),
    "of_five": ("{value} von 5", "{value} out of 5"),
    "game_title": ("Titel", "Title"),
    "min_players": ("Personen, mindestens", "Players, at least"),
    "max_players": ("Personen, höchstens", "Players, at most"),
    "min_minutes": ("Minuten, mindestens", "Minutes, at least"),
    "max_minutes": ("Minuten, höchstens", "Minutes, at most"),
    "min_age": ("Mindestalter (optional)", "Minimum age (optional)"),
    "description_de": ("Beschreibung auf Deutsch (optional)", "German description (optional)"),
    "description_en": ("Beschreibung auf Englisch (optional)", "English description (optional)"),
    "base_game": ("Erweiterung für", "Expansion for"),
    "no_base_game": ("Keine Erweiterung", "Not an expansion"),
    "photo": ("Foto der Schachtel (optional)", "Photo of the box (optional)"),
    "new_photo": ("Neues Foto (optional)", "New photo (optional)"),
    "remove_photo": ("Foto entfernen", "Remove photo"),
    "edit_photo": ("Foto zuschneiden oder drehen", "Crop or turn the photo"),
    "crop_hint": (
        "Zieh den Rahmen oder seine Ecken, um zuzuschneiden. Gespeichert wird beim Speichern.",
        "Drag the frame or its corners to crop. It is kept when you save.",
    ),
    "crop_size": (
        # Filled in by the cover editor script, so the braces stay
        "Ausschnitt: {{width}} % × {{height}} %",
        "Cropped to {{width}} % × {{height}} %",
    ),
    "crop_area": (
        "Ausschnitt; mit den Pfeiltasten verschieben",
        "Crop area; move it with the arrow keys",
    ),
    "corner_nw": (
        "Ecke oben links; mit den Pfeiltasten ziehen",
        "Top left corner; drag with the arrow keys",
    ),
    "corner_ne": (
        "Ecke oben rechts; mit den Pfeiltasten ziehen",
        "Top right corner; drag with the arrow keys",
    ),
    "corner_sw": (
        "Ecke unten links; mit den Pfeiltasten ziehen",
        "Bottom left corner; drag with the arrow keys",
    ),
    "corner_se": (
        "Ecke unten rechts; mit den Pfeiltasten ziehen",
        "Bottom right corner; drag with the arrow keys",
    ),
    "turn_left": ("Nach links drehen", "Turn left"),
    "turn_right": ("Nach rechts drehen", "Turn right"),
    "undo_edits": ("Zuschnitt und Drehung zurücksetzen", "Undo cropping and turning"),
    "strengths_help": (
        "Wie viel davon hat das Spiel? 0 = gar nichts, 5 = sehr viel. „Nicht bewertet“: zählt"
        " für den Vorschlag weder dafür noch dagegen.",
        "How much of this does the game have? 0 = none at all, 5 = a lot. “Not rated”: counts"
        " neither for nor against the game in suggestions.",
    ),
    "not_at_all": ("Gar nicht", "Not at all"),
    "level_bars_legend": ("Balken von links nach rechts:", "Bars, left to right:"),
    "not_rated": ("Nicht bewertet", "Not rated"),
    "delete_game": ("„{title}“ löschen?", "Delete “{title}”?"),
    "cannot_undo": (
        "Das lässt sich nicht rückgängig machen.",
        "This can't be undone.",
    ),
    "has_expansions": (
        "Das Spiel hat noch Erweiterungen. Lösche diese zuerst oder ordne sie anders zu:",
        "This game still has expansions. Delete or reassign them first:",
    ),
    "admin": ("Verwaltung", "Admin"),
    "password": ("Passwort", "Password"),
    "new_password": ("Neues Passwort", "New password"),
    "password_hint": ("Mindestens 8 Zeichen.", "At least 8 characters."),
    "log_in": ("Anmelden", "Log in"),
    "log_out": ("Abmelden", "Log out"),
    "change_password": ("Passwort ändern", "Change password"),
    "api_tokens": ("API-Schlüssel", "API keys"),
    "api_tokens_help": (
        "Ein hier gespeicherter Schlüssel gilt sofort und hat Vorrang vor dem aus den"
        " Servereinstellungen. Gespeicherte Schlüssel werden nicht wieder angezeigt und stehen"
        " auch in den Datenbank-Sicherungen.",
        "A key saved here works at once and wins over the one from the server settings. Saved"
        " keys are never shown again, and they are also in the database backups.",
    ),
    "api_token_bgdb": ("BGDB (theboardgamedb.com)", "BGDB (theboardgamedb.com)"),
    "api_token_bgdb_hint": (
        "Optional: ohne Schlüssel gelten BGDBs niedrigere Grenzen.",
        "Optional: without a key, BGDB's lower limits apply.",
    ),
    "api_token_gameupc": ("GameUPC (Barcodes)", "GameUPC (barcodes)"),
    "api_token_gameupc_hint": (
        "Optional: Mit Schlüssel werden Barcodes zuerst bei GameUPC nachgeschlagen, dann bei"
        " BGDB. GameUPCs öffentlicher Testschlüssel wird nicht verwendet.",
        "Optional: with a key, barcodes are looked up at GameUPC first, then at BGDB. GameUPC's"
        " public test key is not used.",
    ),
    "upc_verified": ("Dieser Barcode gehört zu", "This barcode belongs to"),
    "upc_suggestions": ("Vorschläge von GameUPC", "Suggestions from GameUPC"),
    "upc_choose": (
        "Noch nicht bestätigt: Wähle das Spiel auf deiner Schachtel.",
        "Not confirmed yet: choose the game on your box.",
    ),
    "upc_confidence": ("{percent} % sicher", "{percent}% sure"),
    "upc_this_one": ("Dieses", "This one"),
    "upc_none_fits": (
        "Keins davon? Suche unten nach dem Titel.",
        "None of these? Search for the title below.",
    ),
    "upc_chosen": (
        "Gewählt: {name}. Wähle jetzt den Eintrag, aus dem die Angaben kommen sollen.",
        "Chosen: {name}. Now choose the entry the details should come from.",
    ),
    "upc_failed_limit": (
        "GameUPC hat heute genug Anfragen; es wurde bei BGDB gesucht.",
        "GameUPC has had enough requests for today; BGDB was searched instead.",
    ),
    "upc_failed_refused": (
        "GameUPC hat den Schlüssel abgelehnt; es wurde bei BGDB gesucht. Prüfe ihn unter"
        " API-Schlüssel.",
        "GameUPC refused the key; BGDB was searched instead. Check it under API keys.",
    ),
    "upc_failed_unavailable": (
        "GameUPC war nicht erreichbar; es wurde bei BGDB gesucht.",
        "GameUPC couldn't be reached; BGDB was searched instead.",
    ),
    "upc_credit": ("Barcode-Zuordnungen von", "Barcode matches from"),
    "upc_match_note": (
        "GameUPC hat den Barcode diesem Spiel zugeordnet:",
        "GameUPC matched the barcode to",
    ),
    "upc_match_link_later": (
        "Mit einem BGG-Schlüssel lässt es sich hier mit einem Klick verknüpfen, samt Titelbild.",
        "With a BGG key, it can be linked here in one click, cover included.",
    ),
    "upc_link_match": (
        "Mit diesem BGG-Spiel verknüpfen (#{id})",
        "Link to this BGG game (#{id})",
    ),
    "upc_remove_match": (
        "Falsches Spiel: Zuordnung entfernen",
        "Wrong game: remove this match",
    ),
    "upc_cover_coming": (
        "Nach dem Speichern wird das Spiel mit diesem BoardGameGeek-Spiel verknüpft, wenn es"
        " noch frei ist.",
        "After saving, the game is linked to this BoardGameGeek game, unless another game"
        " already is.",
    ),
    "api_token_more": ("Wozu, und wie bekomme ich ihn?", "What for, and how to get one?"),
    "api_token_get": ("So bekommst du ihn:", "How to get one:"),
    "api_token_gameupc_get": (
        "GameUPC hat keine Anmeldung: Schreib eine E-Mail und bitte um einen Schlüssel für die"
        " Produktionsdatenbank (v1), für eine kleine private App ohne kommerzielle Nutzung. Die"
        " Adresse steht ganz unten auf gameupc.com.",
        "GameUPC has no sign-up: write an email asking for a key for the production database"
        " (v1), for a small private, non-commercial app. The address is at the very bottom of"
        " gameupc.com.",
    ),
    "api_token_bgdb_get": (
        "Lege auf theboardgamedb.com ein kostenloses Konto an und hol dir den Schlüssel dann"
        " unter Konto → API:",
        "Create a free account on theboardgamedb.com, then claim the key under Account → API:",
    ),
    "api_token_bgg_get": (
        "Melde unter „Applications“ auf boardgamegeek.com eine Anwendung an (nicht kommerziell"
        " ist kostenlos). Die Freigabe kann eine Woche oder länger dauern; danach erstellst du"
        " dort unter „Tokens“ den Schlüssel.",
        'Register an application under "Applications" on boardgamegeek.com (non-commercial use'
        " is free). Approval can take a week or more; then create the key there under"
        ' "Tokens".',
    ),
    "api_token_bgg": ("BoardGameGeek", "BoardGameGeek"),
    "api_token_bgg_hint": (
        "Ohne Schlüssel zeigt die App nichts von BGG.",
        "Without a key, the app shows nothing from BGG.",
    ),
    "api_token_saved": ("Hier gespeichert", "Saved here"),
    "api_token_server": ("Aus den Servereinstellungen", "From the server settings"),
    "api_token_none": ("Keiner", "None"),
    "api_token_in_use": ("Verwendet: {source}", "In use: {source}"),
    "api_token_new": ("Neuer Schlüssel für {service}", "New key for {service}"),
    "api_token_remove": ("Gespeicherten Schlüssel entfernen", "Remove the saved key"),
    "api_token_was_saved": ("Schlüssel gespeichert.", "Key saved."),
    "api_token_was_removed": (
        "Gespeicherter Schlüssel entfernt; es gilt wieder die Servereinstellung.",
        "Saved key removed; the server setting applies again.",
    ),
    "api_access": ("Zugang für Skripte (API)", "Access for scripts (API)"),
    "api_access_help": (
        "Mit diesem Schlüssel können Skripte über /api/v1 Spiele lesen, anlegen und ändern,"
        " wie in der Verwaltung. Es gibt nur einen; ein neuer ersetzt den alten sofort.",
        "With this key, scripts can read, add and change games through /api/v1, as in the admin"
        " area. There is only one; a new one replaces the old one at once.",
    ),
    "api_access_new_key": (
        "Neuer Schlüssel. Kopiere ihn jetzt, er wird nicht wieder angezeigt:",
        "New key. Copy it now, it won't be shown again:",
    ),
    "api_access_on": ("An, Schlüssel vom {since} (UTC).", "On, key from {since} (UTC)."),
    "api_access_off": ("Aus: Es gibt keinen Schlüssel.", "Off: there is no key."),
    "api_access_create": ("Schlüssel erstellen", "Create a key"),
    "api_access_rotate": ("Schlüssel erneuern", "Rotate the key"),
    "api_access_rotate_confirm": (
        "Der jetzige Schlüssel gilt dann sofort nicht mehr. Neuen Schlüssel erstellen?",
        "The current key stops working at once. Create a new key?",
    ),
    "api_access_rotated": (
        "Schlüssel erneuert: Der alte gilt nicht mehr.",
        "Key rotated: the old one no longer works.",
    ),
    "api_access_copy": ("Schlüssel kopieren", "Copy the key"),
    "api_access_copy_env": (
        "Als Env-Datei kopieren (Adresse und Schlüssel)",
        "Copy as env file (address and key)",
    ),
    "copied": ("Kopiert", "Copied"),
    "copy_manually": (
        "Kopieren ging nicht; der Text ist markiert, kopiere ihn mit Strg+C.",
        "Copying didn't work; the text is selected, copy it with Ctrl+C.",
    ),
    "api_access_revoke": ("Zugang beenden", "Turn access off"),
    "api_access_was_revoked": (
        "Zugang beendet; der Schlüssel gilt nicht mehr.",
        "Access turned off; the key no longer works.",
    ),
    "error_api_token": (
        "Ein Schlüssel hat 8 bis 500 Zeichen, ohne Leerzeichen und Umlaute.",
        "A key has 8 to 500 characters, without spaces or accented letters.",
    ),
    "setup_title": ("Verwaltung einrichten", "Set up the admin area"),
    "setup_help": (
        "Lege ein Passwort für die Verwaltung fest. Den Einrichtungscode findest du"
        " im Protokoll des Containers.",
        "Choose a password for the admin area. You can find the setup code in the container's log.",
    ),
    "setup_code": ("Einrichtungscode", "Setup code"),
    "profiles": ("Profile", "Profiles"),
    "admin_answers": ("Vorlieben", "Preferences"),
    "admin_answers_help": (
        "Nur zum Ansehen: ändern kann sie nur die Person selbst, unter „Meine Vorlieben“.",
        "Read only: only the person can change them, under “My preferences”.",
    ),
    "admin_none": ("keine", "none"),
    "delete_profile": ("Profil löschen", "Delete profile"),
    "delete_profile_help": (
        "Löscht das Profil und alle seine Vorlieben. Das lässt sich nicht rückgängig machen.",
        "Deletes the profile and all its preferences. This can't be undone.",
    ),
    "admin_keep_help": (
        "Ein Gastprofil wird {days} Tage nach dem Anlegen gelöscht. Behalten macht es zu einem"
        " normalen Profil.",
        "A guest profile is deleted {days} days after it was made. Keeping it makes it a regular"
        " profile.",
    ),
    "admin_keep_profile": ("Profil dauerhaft behalten", "Keep the profile for good"),
    "remove_pin_help": (
        "Ohne PIN kann das Profil wieder geöffnet und eine neue PIN festgelegt werden.",
        "Without a PIN, the profile can be opened again and a new PIN can be set.",
    ),
    "error_password_wrong": ("Das Passwort ist falsch.", "Wrong password."),
    "error_password_length": (
        "Das Passwort muss 8 bis 200 Zeichen lang sein.",
        "The password must have 8 to 200 characters.",
    ),
    "error_setup_code": ("Der Einrichtungscode ist falsch.", "Wrong setup code."),
    "error_title": (
        "Bitte gib einen Titel mit höchstens 120 Zeichen ein.",
        "Please enter a title with at most 120 characters.",
    ),
    "error_players": (
        "Bitte prüfe die Personenzahl (1 bis 99, mindestens ≤ höchstens).",
        "Please check the number of players (1 to 99, at least ≤ at most).",
    ),
    "error_minutes": (
        "Bitte prüfe die Spieldauer (1 bis 1440 Minuten, mindestens ≤ höchstens).",
        "Please check the playing time (1 to 1440 minutes, at least ≤ at most).",
    ),
    "error_age": (
        "Bitte gib ein Mindestalter von 0 bis 99 ein.",
        "Please enter a minimum age from 0 to 99.",
    ),
    "error_description": (
        "Eine Beschreibung darf höchstens 5000 Zeichen lang sein.",
        "A description can have at most 5000 characters.",
    ),
    "error_photo": (
        "Das Foto konnte nicht verwendet werden. Möglich sind JPEG, PNG und WebP"
        " mit höchstens 60 Megapixeln.",
        "The photo could not be used. JPEG, PNG and WebP with at most 60 megapixels are supported.",
    ),
    "error_photo_again": (
        "Bitte wähle das Foto noch einmal aus.",
        "Please choose the photo again.",
    ),
    "photo_too_large": (
        "Das Foto ist größer als 24 MB. Bitte wähle ein kleineres.",
        "The photo is larger than 24 MB. Please choose a smaller one.",
    ),
    "unsaved": (
        "Deine Änderungen sind noch nicht gespeichert. Sprache trotzdem wechseln?",
        "Your changes are not saved yet. Switch the language anyway?",
    ),
    "error_base": (
        "Dieses Spiel kann nicht als Grundspiel gewählt werden.",
        "This game can't be chosen as the base game.",
    ),
    "traits": ("Eigenschaften", "Properties"),
    "traits_help": (
        "Diese Liste sehen alle in ihren Vorlieben und beim Bearbeiten von Spielen.",
        "Everyone sees this list in their preferences and when editing games.",
    ),
    "features_admin_help": (
        "Ein Spiel hat sie, wenn es einen ihrer Tags hat. Alle können sie mögen oder"
        " „Nein danke“ sagen.",
        "A game has one when it has one of its tags. Players like it or say “no thanks”.",
    ),
    "levels_admin_help": (
        "Jedes Spiel bekommt 0 bis 5. Alle wählen, wie viel davon sie wollen.",
        "Every game gets 0 to 5. Players choose how much of it they want.",
    ),
    "move_up": ("„{name}“ nach oben", "Move “{name}” up"),
    "move_down": ("„{name}“ nach unten", "Move “{name}” down"),
    "add_feature": ("Merkmal hinzufügen", "Add feature"),
    "add_level": ("Stufe hinzufügen", "Add level"),
    "kind_feature": (
        "Merkmal: kommt im Spiel vor oder nicht.",
        "Feature: a game has it or not.",
    ),
    "kind_level": (
        "Stufe: wie viel davon ein Spiel hat, 0 bis 5.",
        "Level: how much of it a game has, 0 to 5.",
    ),
    "name_de": ("Name auf Deutsch", "German name"),
    "name_en": ("Name auf Englisch", "English name"),
    "explanation_de": ("Erklärung auf Deutsch", "German explanation"),
    "explanation_en": ("Erklärung auf Englisch", "English explanation"),
    "counting_tags": ("Tags, die dafür zählen", "Tags that count for it"),
    "counting_tags_help": (
        "Hat ein Spiel einen dieser Tags, hat es dieses Merkmal.",
        "A game with any of these tags has this feature.",
    ),
    "error_trait_text": (
        "Beide Namen sind nötig (bis 40 Zeichen), Erklärungen bis 200 Zeichen.",
        "Both names are needed (up to 40 characters), explanations up to 200.",
    ),
    "delete_trait": ("„{name}“ löschen?", "Delete “{name}”?"),
    "trait_usage": (
        "Vorlieben von {profiles} Profilen und Werte von {games} Spielen gehen dabei verloren.",
        "Preferences of {profiles} profiles and values of {games} games will be lost.",
    ),
    "feature_usage": (
        "Vorlieben von {profiles} Profilen gehen verloren. {games} Spiele behalten ihre Tags.",
        "Preferences of {profiles} profiles will be lost. {games} games keep their tags.",
    ),
    "error_trait_exists": (
        "Eine Eigenschaft mit diesem Namen gibt es schon.",
        "A property with this name already exists.",
    ),
    "trait_kept": (
        "Komplexität bleibt, weil die Lobby danach filtert. Du kannst Namen und Erklärung ändern.",
        "Complexity stays, because the lobby filters by it. You can change its name and"
        " explanation.",
    ),
    "manage_tags": ("Tags verwalten", "Manage tags"),
    "tags_admin_help": (
        "Umbenennen auf den Namen eines anderen Tags führt beide zusammen. Tags, die kein Spiel"
        " hat und keine Eigenschaft zählt, verschwinden von selbst.",
        "Renaming a tag to another tag's name merges the two. Tags no game has and no feature"
        " counts disappear by themselves.",
    ),
    "tag_name": ("Name von „{name}“", "Name of “{name}”"),
    "rename": ("Umbenennen", "Rename"),
    "delete_tag": ("„{name}“ löschen?", "Delete “{name}”?"),
    "tag_games": ("{count} Spiele", "{count} games"),
    "tag_games_one": ("1 Spiel", "1 game"),
    "tag_delete_help": (
        "Der Tag verschwindet aus {count} Spielen und zählt für kein Merkmal mehr.",
        "The tag disappears from {count} games and no longer counts for any feature.",
    ),
    "tag_renamed": ("Umbenannt.", "Renamed."),
    "tag_merged": ("Zusammengeführt.", "Merged."),
    "tag_deleted": ("Gelöscht.", "Deleted."),
    "error_tag_name": (
        "Ein Tag-Name braucht 1 bis 60 sichtbare Zeichen.",
        "A tag name needs 1 to 60 visible characters.",
    ),
    "lobbies": ("Lobbys", "Lobbies"),
    "lobby_code": ("Code", "Code"),
    "join": ("Beitreten", "Join"),
    "lobby_missing": (
        "Diese Lobby gibt es nicht (mehr). Prüf den Code.",
        "This lobby doesn't exist (any more). Check the code.",
    ),
    "open_lobbies": ("Offene Lobbys", "Open lobbies"),
    "no_lobbies": ("Gerade ist keine Lobby offen.", "No lobby is open right now."),
    "lobby_host": ("von {name}", "by {name}"),
    "lobby_members_one": ("1 Person", "1 person"),
    "lobby_members": ("{count} Personen", "{count} people"),
    "open_lobby": ("Lobby eröffnen", "Open a lobby"),
    "lobby_needs_profile": (
        "Wähle zuerst dein Profil, um mitzumachen.",
        "Choose your profile first to take part.",
    ),
    "choose_profile_link": ("Zur Profilauswahl", "Choose a profile"),
    "players_auto": ("alle in der Lobby", "everyone in the lobby"),
    "lobby_limits_hint": (
        "Leer lassen, wenn es egal ist. Ohne Personenzahl zählen alle in der Lobby, mindestens"
        " zwei; ohne Alter das der jüngsten Person unter 18 laut Profil, ein eingetragenes gilt"
        " stattdessen.",
        "Leave empty if it doesn't matter. Without a number of players, everyone in the lobby"
        " counts, at least two; without an age, that of the youngest player under 18 by their"
        " profile; one typed in counts instead.",
    ),
    "lobby_title": ("Lobby {code}", "Lobby {code}"),
    "lobby_share": (
        "Zum Mitmachen: Code {code} unter „Lobbys“ eingeben.",
        "To join: enter code {code} under “Lobbies”.",
    ),
    "lobby_settings": ("Einstellungen", "Settings"),
    "close_lobby": ("Lobby schließen", "Close lobby"),
    "close_lobby_hint": (
        "Beendet die Lobby für alle. Sonst schließt sie sich nach 12 Stunden von selbst.",
        "Ends the lobby for everyone. Otherwise it closes by itself after 12 hours.",
    ),
    "close_lobby_admin_hint": (
        "Als Admin kannst du jede Lobby für alle beenden.",
        "As the admin you can end any lobby for everyone.",
    ),
    "all_lobbies": ("Alle Lobbys", "All lobbies"),
    "lobby_who": ("Wer ist dabei?", "Who's in?"),
    "host": ("leitet", "host"),
    "live_summary": ("Dabei: {names}.", "In the lobby: {names}."),
    "close_lobby_confirm": (
        "Lobby für alle schließen?",
        "Close the lobby for everyone?",
    ),
    "leave_lobby": ("Lobby verlassen", "Leave lobby"),
    "join_as": ("Als {name} beitreten", "Join as {name}"),
    "limit_up_to_minutes": ("bis {minutes} Min.", "up to {minutes} min"),
    "limit_from_age": ("ab {age} Jahren", "age {age}+"),
    "limit_from_age_auto": (
        "ab {age} Jahren (jüngste Person)",
        "age {age}+ (youngest player)",
    ),
    "birth_date": ("Geburtsdatum", "Date of birth"),
    "birth_date_hint": (
        "Freiwillig. Steht bei Vorschlägen oder in einer Lobby kein Alter, zählt das Alter der"
        " jüngsten Person unter 18, damit nur Spiele für ihr Alter kommen. Andere sehen nur"
        " dieses Alter, nie das Datum.",
        "Optional. When suggestions or a lobby have no age set, the age of the youngest player"
        " under 18 counts, so only games for their age come up. Others only see that age, never"
        " the date.",
    ),
    "error_birth_date": (
        "Das Geburtsdatum wurde nicht gespeichert, alles andere schon. Bitte ein Datum zwischen"
        " 1900 und heute angeben, oder das Feld leer lassen.",
        "The date of birth wasn't saved, everything else was. Please give a date between 1900"
        " and today, or leave the field empty.",
    ),
    "error_birth_date_admin": (
        "Bitte ein Geburtsdatum zwischen 1900 und heute angeben, oder das Feld leer lassen.",
        "Please give a date of birth between 1900 and today, or leave the field empty.",
    ),
    "age_years": ("{age} Jahre", "{age} years"),
    "save_birth_date": ("Geburtsdatum speichern", "Save date of birth"),
    "limit_up_to_complexity": ("Komplexität bis {value}", "complexity up to {value}"),
    "has_voted": ("hat abgestimmt", "has voted"),
    "vote_stale": (
        "Die Abstimmung ist inzwischen weiter. Schau dir die aktuelle Runde an.",
        "The vote has moved on meanwhile. Have a look at the current round.",
    ),
    "start_voting": ("Abstimmung starten", "Start the vote"),
    "start_voting_hint": (
        "Alle stimmen dann über diese Spiele ab. Wer noch kommt, kann mitstimmen.",
        "Everyone then votes on these games. Anyone who joins later can vote too.",
    ),
    "waiting_for_host": (
        "Wer die Lobby leitet, startet die Abstimmung.",
        "Whoever runs the lobby starts the vote.",
    ),
    "nothing_to_vote": (
        "Kein Spiel passt, deshalb gibt es nichts abzustimmen.",
        "No game fits, so there is nothing to vote on.",
    ),
    "round_of": ("Runde {round} von {total}", "Round {round} of {total}"),
    "round_rejected": (
        "Mindestens die Hälfte wollte keins der letzten Spiele. Hier kommen die nächsten.",
        "At least half of you wanted none of the last games. Here are the next ones.",
    ),
    "vote_hint": (
        "Wähle dein Lieblingsspiel. Du kannst deine Wahl ändern, bis alle abgestimmt haben.",
        "Pick your favourite. You can change your choice until everyone has voted.",
    ),
    "votes_cast": ("{count} von {total} haben abgestimmt.", "{count} of {total} have voted."),
    "no_longer_fits": (
        "Passt nicht mehr zur Personenzahl, seit sich die Lobby geändert hat.",
        "No longer fits the number of players since the lobby changed.",
    ),
    "vote_for": ("{title} wählen", "Vote for {title}"),
    "my_vote": ("Deine Wahl ✓", "Your choice ✓"),
    "vote_nothing": ("Nichts davon will ich spielen", "Nothing I want to play"),
    "end_round": ("Jetzt auswerten", "Count the votes now"),
    "end_round_hint": (
        "Zählt die Stimmen, die schon abgegeben sind, ohne auf die anderen zu warten."
        " Sonst endet die Runde von selbst, wenn alle abgestimmt haben.",
        "Counts the votes cast so far without waiting for the others."
        " Otherwise the round ends by itself once everyone has voted.",
    ),
    "end_round_needs_vote": (
        "Geht, sobald jemand abgestimmt hat. Die Runde endet von selbst, wenn alle abgestimmt"
        " haben.",
        "Possible once someone has voted. The round ends by itself once everyone has voted.",
    ),
    "end_round_confirm_one": (
        "Erst 1 von {total} hat abgestimmt. Trotzdem jetzt auswerten?",
        "Only 1 of {total} has voted. Count the votes anyway?",
    ),
    "end_round_confirm": (
        "Erst {count} von {total} haben abgestimmt. Trotzdem jetzt auswerten?",
        "Only {count} of {total} have voted. Count the votes anyway?",
    ),
    "winner_intro": ("Ihr spielt:", "You're playing:"),
    "winner_deleted": ("ein Spiel, das inzwischen gelöscht wurde", "a game that was deleted since"),
    "outcome_votes": ("Die meisten Stimmen.", "Most votes."),
    "outcome_last_round": (
        "Nach der letzten Runde: das Spiel mit den meisten Stimmen bisher.",
        "After the last round: the game with the most votes so far.",
    ),
    "outcome_no_more_games": (
        "Es passen keine weiteren Spiele: das Spiel mit den meisten Stimmen bisher.",
        "No further games fit: the game with the most votes so far.",
    ),
    "last_round_votes": ("Stimmen der letzten Runde", "Votes in the last round"),
    "vote_again": ("Neu abstimmen", "Vote again"),
    "settings_after_vote": (
        "Die Grenzen lassen sich ändern, sobald neu abgestimmt wird.",
        "The limits can be changed once you vote again.",
    ),
    "suggested_by": ("Vorgeschlagen von {names}", "Suggested by {names}"),
    "also_suggested": ("Außerdem vorgeschlagen", "Also suggested"),
    "browse_for_lobby": ("Alle Spiele ansehen und vorschlagen", "Browse all games and suggest"),
    "lobby_games_title": ("Spiele für Lobby {code}", "Games for lobby {code}"),
    "back_to_lobby": ("Zurück zur Lobby", "Back to the lobby"),
    "lobby_games_hint": (
        "Die Prozentzahl zeigt, wie gut ein Spiel zu allen in der Lobby passt. Vorgeschlagene"
        " Spiele kommen zusätzlich zu den automatischen in die Abstimmung.",
        "The percentage shows how well a game suits everyone in the lobby. Suggested games join"
        " the vote in addition to the automatic ones.",
    ),
    "sort_by": ("Sortieren nach", "Sort by"),
    "pages": ("Seiten", "Pages"),
    "previous_page": ("Vorherige Seite", "Previous page"),
    "next_page": ("Nächste Seite", "Next page"),
    "page_of": ("Seite {page} von {pages}", "Page {page} of {pages}"),
    "sort_match": ("Übereinstimmung", "Best match"),
    "sort_title": ("Titel", "Title"),
    "sort_order": ("Reihenfolge", "Order"),
    "order_desc": ("Absteigend", "Descending"),
    "order_asc": ("Aufsteigend", "Ascending"),
    "view": ("Ansicht", "View"),
    "view_list": ("Liste", "List"),
    "view_tiles": ("Kacheln", "Tiles"),
    "suggest_game": ("{title} vorschlagen", "Suggest {title}"),
    "withdraw_game": ("Vorschlag „{title}“ zurückziehen", "Withdraw “{title}”"),
    "you_suggested": ("Von dir vorgeschlagen ✓", "Suggested by you ✓"),
    "state_top": ("Schon unter den Vorschlägen", "Already among the suggestions"),
    "state_in_vote": ("Steht schon zur Wahl", "Already in the vote"),
    "state_earlier": (
        "War schon in einer früheren Runde dran",
        "Was already in an earlier round",
    ),
    "state_why_players": ("Passt nicht zur Personenzahl", "Doesn't fit the number of players"),
    "state_why_minutes": ("Dauert zu lange", "Takes too long"),
    "state_why_age": ("Erst für Ältere", "Only for older players"),
    "state_why_complexity": ("Zu komplex für die Lobby", "Too complex for the lobby"),
    "done_suggested": ("Vorgeschlagen.", "Suggested."),
    "done_withdrawn": ("Vorschlag zurückgezogen.", "Suggestion withdrawn."),
    "done_not_withdrawn": (
        "Der Vorschlag wurde nicht zurückgezogen. Nach dem Start der Abstimmung bleibt er.",
        "The suggestion wasn't withdrawn. Once the vote has started, it stays.",
    ),
    "done_doesnt_fit": (
        "Das Spiel passt nicht zu den Grenzen der Lobby.",
        "This game doesn't fit the lobby's limits.",
    ),
    "done_shown_before": (
        "Das Spiel war schon in einer früheren Runde dran.",
        "This game was already in an earlier round.",
    ),
    "done_finished": (
        "Die Abstimmung ist vorbei. Neue Vorschläge gibt es, wenn neu abgestimmt wird.",
        "The vote is over. New suggestions are possible once you vote again.",
    ),
    "done_not_member": (
        "Tritt zuerst der Lobby bei, um Spiele vorzuschlagen.",
        "Join the lobby first to suggest games.",
    ),
    "done_unknown": ("Dieses Spiel gibt es nicht (mehr).", "This game doesn't exist (any more)."),
    "show_qr": ("QR-Code zum Mitmachen", "QR code for joining"),
    "qr_alt": (
        "QR-Code mit der Adresse von Lobby {code}",
        "QR code with the address of lobby {code}",
    ),
    "join_heading": ("Mitmachen", "Join in"),
    "choose_my_profile": ("Ich habe ein Profil", "I have a profile"),
    "join_as_guest": ("Als Gast mitmachen", "Join as a guest"),
    "guest_hint": (
        "Sag kurz, was du magst. Den Rest kannst du später unter „Meine Vorlieben“ einstellen.",
        "Say briefly what you like. You can set everything else later under “My preferences”.",
    ),
    "feel_like": ("Mag ich", "I like it"),
    "feel_must": ("Unbedingt", "Must have"),
    "error_guest_name_taken": (
        "Diesen Namen gibt es schon. Nimm einen anderen oder wähle dein Profil.",
        "This name is taken. Pick another one or choose your profile.",
    ),
    "guest": ("Gast", "guest"),
    "guest_note": (
        "Du bist als Gast hier. Dein Profil wird {days} Tage nach dem Anlegen gelöscht, außer du"
        " behältst es.",
        "You're here as a guest. Your profile is deleted {days} days after it was made, unless"
        " you keep it.",
    ),
    "keep_profile": ("Profil behalten", "Keep my profile"),
    "profile_kept": ("Dein Profil bleibt.", "Your profile stays."),
    "we_play_it": ("Das spielen wir", "We're playing it"),
    "we_play_it_hint": (
        "Trägt das Spiel für alle in der Lobby in die Spielhistorie ein.",
        "Adds the game to the history of everyone in the lobby.",
    ),
    "logged_play": ("Am {date} als gespielt eingetragen.", "Logged as played on {date}."),
    "how_was_it": ("Wie war’s?", "How was it?"),
    "stars_label": ("{count} von 5 Sternen", "{count} of 5 stars"),
    "my_plays": ("Meine Partien", "My plays"),
    "my_plays_hint": (
        "Deine Sterne fließen in deine Übereinstimmung mit dem Spiel ein. Kürzlich gespielte"
        " Spiele rücken für zwei Wochen etwas nach hinten.",
        "Your stars count towards your match with the game. Recently played games move back a"
        " little for two weeks.",
    ),
    "played_with": ("Mit {names}", "With {names}"),
    "no_plays": (
        "Noch keine Partien. Sie kommen dazu, wenn in einer Lobby „Das spielen wir“ gedrückt wird.",
        "No plays yet. They appear when someone presses “We're playing it” in a lobby.",
    ),
    "history": ("Gespielt", "Played"),
    "guest_title": ("Deine Spielvorlieben", "Your game preferences"),
    "guest_intro": (
        "Fülle das vor deinem Besuch aus, am besten auf deinem Handy. Du bekommst einen Link:"
        " Öffne ihn bei uns im WLAN, dann ist dein Profil sofort bereit für die Spielauswahl.",
        "Fill this in before your visit, ideally on your phone. You'll get a link: open it on"
        " our Wi-Fi and your profile is ready for choosing games right away.",
    ),
    "guest_make_link": ("Link erstellen", "Make my link"),
    "guest_your_link": ("Dein Link", "Your link"),
    "guest_link_hint": (
        "Dieser Browser merkt sich deine Antworten und den Link. Wenn du bei uns bist, öffne"
        " einfach diese Seite noch einmal auf demselben Gerät und tippe auf den Link. Zur"
        " Sicherheit kopiere ihn oder schick ihn dir selbst: Im privaten Modus oder nach"
        " längerer Zeit vergessen manche Browser ihn.",
        "This browser remembers your answers and the link. When you're with us, just open this"
        " page again on the same device and tap the link. To be safe, copy it or send it to"
        " yourself: in private mode or after a while, some browsers forget it.",
    ),
    "guest_link_not_kept": (
        "Dieser Browser kann sich nichts merken, zum Beispiel im privaten Modus. Kopiere den"
        " Link oder schick ihn dir selbst und öffne ihn, wenn du bei uns bist.",
        "This browser can't remember anything, for example in private mode. Copy the link or"
        " send it to yourself, and open it when you're with us.",
    ),
    "guest_copy": ("Link kopieren", "Copy link"),
    "guest_copied": ("Kopiert", "Copied"),
    "guest_share": ("Teilen", "Share"),
    "guest_share_title": ("Mein Casa-Ludica-Profil", "My Casa Ludica profile"),
    "guest_privacy": (
        "Deine Antworten stehen nur im Link und in diesem Browser. "
        "Diese Seite speichert nichts auf einem Server.",
        "Your answers are only in the link and in this browser. "
        "This page stores nothing on a server.",
    ),
    "welcome_title": ("Willkommen!", "Welcome!"),
    "welcome_intro": (
        "Das hast du vorab ausgefüllt. Speichere es, dann ist dein Profil bereit:",
        "This is what you filled in before your visit. Save it and your profile is ready:",
    ),
    "welcome_answers": ("Deine Antworten", "Your answers"),
    "welcome_signed_in": (
        "Dieses Gerät nutzt schon das Profil „{name}“.",
        "This device already uses the profile “{name}”.",
    ),
    "welcome_into_mine": ("In „{name}“ übernehmen", "Save into “{name}”"),
    "welcome_or_mine": ("Oder ins Profil auf diesem Gerät", "Or into the profile on this device"),
    "welcome_into_mine_hint": (
        "Die Antworten oben ersetzen dort deine bisherigen dazu, alles andere bleibt.",
        "The answers above replace yours for those questions; everything else stays.",
    ),
    "welcome_no_answers": (
        "Diese Seite öffnet sich mit dem Link, den du vor deinem Besuch erstellt hast. "
        "Ohne ihn kannst du einfach ein neues Profil anlegen.",
        "This page opens with the link you made before your visit. "
        "Without it, just create a new profile.",
    ),
    "welcome_broken": (
        "Der Link ist unvollständig. Öffne ihn bitte noch einmal vollständig.",
        "The link is incomplete. Please open the whole link again.",
    ),
    "lent_to": ("Verliehen an {name}", "Lent to {name}"),
    "locations": ("Standorte", "Locations"),
    "locations_help": (
        "Wo die Spiele stehen, z. B. „Wohnzimmerregal“ oder „Keller, Kiste 2“. Den Standort eines"
        " Spiels wählst du auf seiner Seite.",
        "Where the games are kept, e.g. “Living room shelf” or “Basement, box 2”. Choose a"
        " game's location on its page.",
    ),
    "no_locations": ("Noch keine Standorte.", "No locations yet."),
    "new_location": ("Neuer Standort", "New location"),
    "add": ("Hinzufügen", "Add"),
    "location_added": ("Hinzugefügt.", "Added."),
    "location_delete_help": (
        "Die {count} Spiele dort haben danach keinen Standort mehr.",
        "The {count} games there will have no location afterwards.",
    ),
    "location_delete_help_one": (
        "Das Spiel dort hat danach keinen Standort mehr.",
        "The game there will have no location afterwards.",
    ),
    "location_delete_help_none": (
        "Dort steht kein Spiel.",
        "No game is kept there.",
    ),
    "error_location_gone": (
        "Diesen Standort gibt es nicht mehr. Bitte wähle noch einmal.",
        "This location no longer exists. Please choose again.",
    ),
    "error_location_name": (
        "Ein Standort braucht 1 bis 40 sichtbare Zeichen.",
        "A location needs 1 to 40 visible characters.",
    ),
    "error_location_taken": (
        "Diesen Standort gibt es schon.",
        "This location already exists.",
    ),
    "location_is": ("Standort: {name}", "Location: {name}"),
    "location": ("Standort", "Location"),
    "no_location": ("Kein Standort", "No location"),
    "set_location": ("Standort setzen", "Set location"),
    "lent_to_since": ("Verliehen an {name} seit {date}.", "Lent to {name} since {date}."),
    "lend_to": ("Verleihen an", "Lend to"),
    "lend": ("Verleihen", "Lend"),
    "returned": ("Zurückgegeben", "Returned"),
    "delete_after_return": (
        "Hat noch diese Spiele. Das Profil kann gelöscht werden, wenn sie zurück sind:",
        "Still has these games. The profile can be deleted once they're back:",
    ),
    "lent_not_suggested": (
        "Verliehene Spiele werden nicht vorgeschlagen, bis sie zurück sind.",
        "Lent games aren't suggested until they're back.",
    ),
    "borrowed_games": ("Ausgeliehene Spiele", "Games you borrowed"),
    "since": ("seit {date}", "since {date}"),
    "played_once": ("Einmal gespielt, am {date}.", "Played once, on {date}."),
    "played_times": (
        "{count}-mal gespielt, zuletzt am {date}.",
        "Played {count} times, last on {date}.",
    ),
    "average_stars_one": ("{value} von 5 Sternen (1 Bewertung).", "{value} of 5 stars (1 rating)."),
    "average_stars": (
        "Im Schnitt {value} von 5 Sternen ({count} Bewertungen).",
        "{value} of 5 stars on average ({count} ratings).",
    ),
    "played_recently": ("Kürzlich gespielt von {names}", "Played recently by {names}"),
    "lobby_gone": ("Lobby beendet", "Lobby ended"),
    "lobby_gone_help": (
        "Diese Lobby wurde geschlossen oder ist nach 12 Stunden abgelaufen.",
        "This lobby was closed or expired after 12 hours.",
    ),
    "search": ("Suchen", "Search"),
    "search_hint": ("Titel oder Tag, z. B. Dice Rolling", "Title or tag, e.g. Dice Rolling"),
    "filters": ("Filter", "Filters"),
    "must_have": ("Muss vorkommen", "Must include"),
    "search_button": ("Anzeigen", "Show"),
    "reset_filters": ("Alle Spiele", "All games"),
    "found": ("{count} von {total} Spielen", "{count} of {total} games"),
    "all_games_count": ("{total} Spiele", "{total} games"),
    "one_game": ("1 Spiel", "1 game"),
    "nothing_found": (
        "Kein Spiel passt. Versuch es mit weniger Filtern.",
        "No game matches. Try fewer filters.",
    ),
    "suggest": ("Was spielen wir?", "What shall we play?"),
    "who_plays": ("Wer spielt mit?", "Who is playing?"),
    "limit_players": ("Personen", "Players"),
    "limit_minutes": ("Höchstdauer (Minuten)", "Maximum length (minutes)"),
    "limit_age": ("Jüngste Person (Alter)", "Youngest player (age)"),
    "limit_complexity": ("Höchste Komplexität (0–5)", "Maximum complexity (0–5)"),
    "limits_hint": (
        "Leer lassen, wenn es egal ist. Ohne Personenzahl zählen die ausgewählten Personen,"
        " mindestens zwei; ohne Alter das der jüngsten unter 18 laut Profil, ein eingetragenes"
        " gilt stattdessen.",
        "Leave empty if it doesn't matter. Without a number of players, the chosen people"
        " count, at least two; without an age, that of the youngest under 18 by their"
        " profile; one typed in counts instead.",
    ),
    "suggestion_count": ("Anzahl Vorschläge", "Number of suggestions"),
    "show_suggestions": ("Vorschläge zeigen", "Show suggestions"),
    "suggestions_for": ("Vorschläge für {count} Personen", "Suggestions for {count} players"),
    "suggestions_for_one": ("Vorschläge für 1 Person", "Suggestions for 1 player"),
    "fewer_seats": (
        "Es sind {count} Personen ausgewählt, aber weniger Plätze angegeben.",
        "{count} people are chosen, but fewer players are set.",
    ),
    "group_match": ("Wie gut das Spiel zur Runde passt", "How well the game suits the group"),
    "ranking_hint": (
        "Die Prozentzahl zeigt, wie gut ein Spiel zur Runde passt. Abzüge für „Nein danke“"
        " zählen bei der Reihenfolge, nicht in der Prozentzahl.",
        "The percentage shows how well a game suits the group. Deductions for “no thanks”"
        " count for the order, not in the percentage.",
    ),
    "below_line": (
        "Unter dem Strich: Spiele mit etwas, zu dem jemand „Nein danke“ gesagt hat, oder mit"
        " viel mehr davon, als jemand bei „Wie viel davon“ gewählt hat.",
        "Below the line: games with something someone said “no thanks” to, or with far more"
        " of something than someone chose under “How much of it”.",
    ),
    "no_suggestions": (
        "Kein Spiel passt zu diesen Vorgaben.",
        "No game fits these limits.",
    ),
    "percent": ("{value} %", "{value}%"),
    "your_match": ("Passt zu dir: {value}", "Your match: {value}"),
    "because": ("Passt wegen: {traits}", "Good fit for: {traits}"),
    "dislikes": ("{name} mag „{trait}“ nicht.", "{name} doesn't like “{trait}”."),
    "with_expansion": ("Mit der Erweiterung „{title}“", "With the expansion “{title}”"),
    "more_games": ("{count} weitere Spiele passen auch.", "{count} more games fit as well."),
    "more_games_one": ("Ein weiteres Spiel passt auch.", "One more game fits as well."),
    "error_name": (
        "Bitte gib einen gültigen Namen mit höchstens 30 Zeichen ein.",
        "Please enter a valid name with at most 30 characters.",
    ),
    "error_name_taken": ("Diesen Namen gibt es schon.", "This name is already taken."),
    "error_pin_format": (
        "Die PIN muss aus 4 bis 8 Ziffern bestehen.",
        "The PIN must have 4 to 8 digits.",
    ),
    "error_pin_again": (
        "Bitte gib deine PIN noch einmal ein, sonst wird das Profil ohne PIN angelegt.",
        "Please enter your PIN again, or the profile will be created without one.",
    ),
    "error_pin_wrong": ("Die PIN ist falsch.", "Wrong PIN."),
    "error_too_many_profiles": (
        "Von hier wurden gerade viele Profile angelegt. Bitte warte ein paar Minuten.",
        "Many profiles were just made from here. Please wait a few minutes.",
    ),
    "error_too_many": (
        "Zu viele Versuche. Bitte warte 5 Minuten.",
        "Too many attempts. Please wait 5 minutes.",
    ),
}


def choose_language(cookie: str | None, accept_language: str) -> str:
    """The saved choice wins, then the best match of the browser's language list."""
    if cookie in LANGUAGES:
        return cookie
    best, best_weight = DEFAULT_LANGUAGE, 0.0
    for entry in accept_language.split(","):
        tag, _, parameters = entry.strip().partition(";")
        language = tag.strip().lower().split("-")[0]
        try:
            weight = float(parameters.strip().removeprefix("q=")) if parameters else 1.0
        except ValueError:
            continue
        if language in LANGUAGES and weight > best_weight:
            best, best_weight = language, weight
    return best


def translator(language: str) -> Callable[..., str]:
    index = LANGUAGES.index(language)

    def translate(key: str, **values: object) -> str:
        return TEXTS[key][index].format(**values)

    return translate


def number_formatter(language: str) -> Callable[[float], str]:
    """2.5 becomes "2,5" in German; whole numbers have no decimals."""
    return lambda value: f"{value:g}".replace(".", "," if language == "de" else ".")
