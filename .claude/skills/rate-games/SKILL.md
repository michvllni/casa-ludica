---
name: rate-games
description: Rate board games in Casa Ludica. Researches each game the user names (the box's own player-type ratings, BGG, reviews), proposes values for every level (complexity, luck, planning, little waiting, communication, creativity) plus tags such as conflict and theme, and after the user agrees sends them to the app through its API with a key from an env file. Use whenever the user names games to rate, tag, fill in or add to Casa Ludica, sends a photo of a game box or its info box, or says "bewerte", "trag ein", "rate these games", "fill in the levels" — even if the skill isn't named.
---

# Rate games in Casa Ludica

The user names games (or sends box photos). For each one you research it, propose level values
and tags with where each value comes from, let the user agree or change them, and then send them
to the app. The user decides; nothing is sent before they agree.

All calls go through `scripts/casa_ludica_api.py` next to this file (Python standard library
only). It reads the address and key from an env file and never prints the key. Below, `API`
stands for `python3 <this skill's folder>/scripts/casa_ludica_api.py --env <env file>`.

## 1. Connect (once per session)

1. Ask the user for the env file that holds the key, unless they named it already. Suggest
   `~/.config/casa-ludica/api.env`; the script also uses that path when none is given.
2. Run `API check`. Never read, print or `cat` the env file, and never put the key in a command
   line, a file you write elsewhere, or the chat.
3. If the file is missing or the check fails, tell the user what the script said and how to
   fix it:
   - The key comes from the app: Admin → API keys → "Create a key" under API access. It is
     shown only once; creating a new one ends the old one.
   - The file needs two lines, and only the user should be able to read it (`chmod 600`):
     ```
     CASA_LUDICA_URL=https://<the site's address>
     CASA_LUDICA_API_KEY=<the key>
     ```
   - The easiest way: on the API keys page, "Copy as env file" copies both lines; the user pastes
     them into the file with an editor.
   - Or offer to create the file with the URL line and an empty `CASA_LUDICA_API_KEY=` line, so
     the user only pastes the key in. Reading the file is fine while its key line is empty.
   - If the user pastes the key in the chat anyway, write the whole file with the Write tool
     (never through a shell command, which would put the key on a command line), don't repeat
     the key, and suggest rotating it later, since it is now in the chat history.
   - 401 means the key is wrong or was replaced; 429 means too many wrong tries, wait 5 minutes.

## 2. Load what the app knows

Run these once and keep the answers in mind:

- `API get /api/v1/levels` — the levels with their meaning. Rate exactly these slugs.
- `API get /api/v1/features` — the features players like or refuse, and the tags that give a
  game each of them (`main_tag` is the general one).
- `API get /api/v1/tags` — every tag with its `id`, how many `games` have it and the
  `features` it counts toward, spelled as on BGG.
- `API games` — the collection with each game's current levels and tags, without the long
  descriptions (`API get /api/v1/games/<id>` has them for one game).

Games that are rated already are the yardstick: a new game's planning 3 should mean as much
planning as the other games at 3. Mention it when your proposal changes an existing value.

## 3. Find the game

Match the user's name against the collection's titles (ignore case, articles, and edition
words; German and English titles can differ). If several match, ask which one. If none
matches, offer to add it:

- `API get "/api/v1/bgdb/search?q=<title>"` (the script encodes the query), pick the right
  edition with the user, then `API post /api/v1/games` with only `{"bgdb_id": "..."}`. The app
  imports players, times, age, BGG's tags and a complexity from BGDB. Then go on with research
  and step 5 for the new game; compare your values with what was imported. Each BGDB lookup
  counts against a small weekly limit, so search once per game.
- Don't send `tags` in that POST: tags in a request replace all of the game's tags, so BGDB's
  imported ones would be lost. Add tags afterwards with `API tags`.
- Without a BGDB match, send title, min/max players, min/max minutes and min_age from the box or
  your research.

**Link to BoardGameGeek** when the game has no `bgg` yet. "503: BGG has no key on this server"
means skip linking; "503: BGG: busy" means BGG is preparing the answer, so try again after about
10 seconds; 429 means wait as long as Retry-After says.

- `API get "/api/v1/bgg/search?q=<title>"`: BGG's games by title, each with `game_id` when a game
  in the collection is already linked to it. Pick the base game (not an expansion) and the
  edition with the user when it's ambiguous (Monopoly, Cluedo, Scrabble and the like).
- `echo '{"bgg_id": 123}' | API post /api/v1/games/<id>/bgg` links it: BGG's data and cover are
  stored apart from our fields, and the game's page shows the cover when it has no own photo.
  `API delete /api/v1/games/<id>/bgg` undoes a wrong link. BGG answers slowly (5 s between
  requests), so link one game at a time. After a timeout, `API get /api/v1/games/<id>` and
  check `bgg` before trying again: the server may have finished the link.

## 4. Research

Look for, in this order, and note what you found where:

1. **The box's own ratings.** Many publishers print a player-type box, for example KOSMOS's
   info box, Ravensburger's or HABA's bars, or a "Spielertyp" scale. Search for the game's
   name with "Info-Box", "Spielertyp" or the publisher's product page, and use the user's photo
   when they sent one. These win over everything else, since most of the collection is rated
   from them.
2. **BoardGameGeek:** weight (complexity), mechanics and categories, the player-count poll, and
   the description.
3. **Reviews and rules summaries** for what the ratings don't say: how much players talk, wait,
   or attack each other.

Search in German and English. Don't rate from the title alone; if you can't find a game, say so
and ask the user about it.

## 5. Propose values

Each level is 0 to 5 in steps of 0.5, or **not rated** when your research doesn't support a
value. Never fill a level with 0 just because nothing was found: 0 means "not at all" and
counts in the ranking; not rated is skipped.

**From a box rating:** scale its bars to 0–5 (3 of 5 bars → 3; 2 of 4 → 2.5) and say so. Box
labels map like this:

| On the box | Level |
|---|---|
| Planer, Taktiker, Strategie, Planung | planning |
| Glückspilz, Glück, Zufall | luck |
| Kommunikation, Kommunikator, Absprache | communication |
| Kreativität, Kreativer, Fantasie | creativity |
| Komplexität, Regelaufwand, Anspruch | complexity |
| Sofort-Losspieler, Einstieg | low complexity (a high bar means low complexity); confirm with BGG weight |
| Riskierer, Risiko | no level: the feature Risiko, tag "Push Your Luck" (some luck too, if chance decides) |

A label you don't know: describe it and ask which level it fits, instead of guessing.

**Derived from research**, when the box says nothing:

- **complexity** — BGG weight rounded to 0.5 (weight 2.3 → 2.5, 1.7 → 1.5). That is the scale the
  app's BGDB import uses, so imported and researched games match. Adjust by at most 0.5 for what
  reviews say, and say so.
- **luck** — how much dice, card draws or hidden information decide who wins (pure dice race 5,
  card shuffle with choices 2–3, open-information abstract 0).
- **planning** — how far ahead you plan and how much choices matter (none 0, tactical turn by
  turn 2–3, long strategy 4–5).
- **fast** (little waiting) — 5 when everybody plays at once, 4 for very short turns, 2 for long
  turns with nothing to do meanwhile, 0–1 for long downtime. It counts against the most players
  the game allows.
- **communication** — 0 when players never need to talk, 2–3 for open table talk or trading,
  4–5 when talking is the game (party, cooperative discussion, negotiation, explaining words).
- **creativity** — 0 for none, 2–3 for building something of your own (a picture, a story
  piece), 4–5 when drawing, describing, acting or inventing is the game.

**Tags:** propose the features the game clearly has, using tag names from `/api/v1/tags` and
`/api/v1/features` spelled exactly as listed:

- Conflict (attacking others or taking their things, knocking them out): "Take That", or
  "Player Elimination" / "Fighting" when they fit.
- Risk (deciding to push on or keep what you have): "Push Your Luck".
- Time pressure (against the clock or racing each other, quick reactions): "Real-Time",
  "Speed Matching".
- Scary (horror, monsters): "Horror".
- Building (building up a city, territory, network, display or tile picture): "City Building",
  "Territory Building", "Tableau Building", "Network and Route Building", "Tile Placement".
- Investigating & deduction (working out from clues): "Deduction".
- Party & humor (light, funny, big groups): "Party Game", "Humor".
- Teams (teams against each other): "Team-Based Game".
- Theme (getting drawn into a world or story): "Thematic" when the theme carries the game;
  "Storytelling", "Narrative Choice / Paragraph" or "Adventure" when they fit.
- The game's main BGG mechanics and categories for the other features (dice, cards,
  cooperative, bluffing, negotiation, word and quiz, dexterity, ...). Only add a tag that isn't
  in the list yet if BGG uses that exact name, and say that it's new.

Show the proposal per game as a short table: each level with its value (or "not rated") and
its source in a few words ("KOSMOS box: 3 of 5", "BGG weight 2.3", "dice decide most turns"),
then the tags to add and to remove. Then ask the user to agree or change values. Several games
can be proposed together.

## 6. Send

After the user agrees, for each game:

- Levels: `API patch /api/v1/games/<id>` with `{"levels": {"planning": 3, "luck": null, ...}}`
  on standard input. Only the levels given change; `null` makes a level not rated again.
- Tags: `API tags <id> --add "Take That" --add "Thematic" --remove "..."`. This keeps the game's
  other tags. Don't PATCH `tags` directly: that replaces all of them.

Send JSON with a quoted heredoc so the shell changes nothing:

```bash
API patch /api/v1/games/7 <<'JSON'
{"levels": {"complexity": 2, "luck": 1.5, "planning": 3.5, "fast": 3, "communication": 1, "creativity": null}}
JSON
```

The answer is the saved game. Check that it shows your values, then tell the user what changed,
with the link `<CASA_LUDICA_URL><page>` for each game (the `page` field). You may not know the
address; then name the game page path. A 422 names what the app refused; fix that value, don't
retry blindly.

## Features and their tags

`API put /api/v1/features/<slug>/tags` with `{"tags": [...], "main_tag": "..."}` sets which tags
give a game the feature (it replaces the list; names not known yet become new tags) and the main
tag, set on a game when nothing more specific fits. Leaving `main_tag` out clears it, so always
send the current one (from `API get /api/v1/features`) unless the user wants it changed. Propose
the list and let the user agree first.

## Lending and plays

These come up when the user asks, not while rating:

- `API get /api/v1/loans`: which games are away, with whom and since when. A game's own answer
  says it too (`lent_to`).
- Lend: `API post /api/v1/games/<id>/loan` with `{"name": "Bo"}`, the borrower's profile name.
  Back: `API delete /api/v1/games/<id>/loan`. A lent game stays out of suggestions until it's back.
- `API get "/api/v1/plays?game_id=<id>&limit=20"`: what was played when, by whom, and the
  average stars. A game's answer has `plays` and `last_played`.
- Record a play: `API post /api/v1/plays` with `{"game_id": 7, "players": ["Anna", "Bo"],
  "played_on": "2026-12-20"}` (the date may be left out for today). Players need a profile.

## Locations

Where a game is kept, when the user asks:

- `API get /api/v1/locations`: the places with how many games are at each. A game's answer has
  `location` (the place's name, or null).
- Put a game somewhere: `API patch /api/v1/games/<id>` with `{"location": "Wohnzimmerregal"}`;
  `null` takes it off. The place must exist (otherwise 422): add it with `API post
  /api/v1/locations` and `{"name": "..."}` first, after the user agreed to the new place.
- Rename: `API patch /api/v1/locations/<id>` with `{"name": "..."}`. Delete:
  `API delete /api/v1/locations/<id>`; its games keep no place.

## Covers

- `API cover <id> --save <new file>` writes the game's stored cover (own photos are JPEG; BGG's
  can be PNG or WebP, so check the bytes before naming the file): its own photo, else BGG's
  cover kept when the game was linked (`--source own` or `--source bgg` picks one). BGG isn't
  asked, so this costs nothing against BGG's limits. Use it to look at a box's info panel.
- `API cover <id> --upload <photo>` makes a photo the game's own cover (JPEG, PNG or WebP; it is
  turned upright, scaled down and stored without metadata). Only with the user's agreement, for
  example for a box photo they sent; `API delete /api/v1/games/<id>/cover` removes it again.

## Clean up tags

Tags no game has and no feature counts disappear by themselves. When the user asks to tidy the
tags (misspellings, duplicates such as
"dice game" next to "Dice Rolling"), list what you would change from `API get /api/v1/tags` and
let the user agree first, as with ratings:

- Rename: `API patch /api/v1/tags/<id>` with `{"name": "Dice Rolling"}`. The name of another
  tag merges the two: games of both keep the other tag, and the answer says `"merged": true`.
  Prefer BGG's spelling.
- Delete: `API delete /api/v1/tags/<id>`. Its games lose the tag; the answer says how many.
  A tag that a feature counts (its `features` is not empty) is refused with 409: features are
  set up in Admin → Features.

## Preferences

What someone likes, when the user asks which game fits them or what to get next:

- `API get /api/v1/profiles`: the profiles. `API get /api/v1/profiles/<name>`: one with its
  `preferences`: each feature `must`, `like`, `dont_care` or `no_thanks`, each level wanted
  (`null` for don't care) and `minutes` (`null` for any length). Read only: only the person
  changes them in the app.
- Compare them with the collection's levels and tags to find what fits and what is missing.

## Don't

- Don't send anything the user hasn't agreed to.
- Don't change title, players, times or descriptions of an existing game unless the user asks.
- Don't delete games; the API can't, and that stays in the admin area.
- Don't change a cover, lend a game or record a play the user hasn't asked for.
- Don't rename, merge or delete tags the user hasn't agreed to.
- Don't add, rename or delete places, or move a game, unless the user asks.
- Don't show, log or store the key anywhere but the env file.
