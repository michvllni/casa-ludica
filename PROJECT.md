# Casa Ludica: roadmap, plan and decisions

Board game recommendations for a group: everyone has a taste profile, someone opens a lobby, and the group
votes on a shortlist from the games in the house.

This file is the single place for project status. Update it in the same commit as the work it describes.

**Last updated:** 2026-12-18
**Current phase:** 3, BGDB, BGG and barcode scanning
**Next step:** switch BGG on when the token arrives and check the first real answers; the guest
route test from a laptop when one is at hand
**Repository:** https://github.com/michvllni/casa-ludica

## Contents

1. [Roadmap](#roadmap)
2. [Waiting on](#waiting-on)
3. [Plan](#plan)
4. [Decisions](#decisions)
5. [Open questions](#open-questions)
6. [Risks](#risks)
7. [Progress log](#progress-log)

## Roadmap

Status: `todo`, `in progress`, `blocked`, `done`. A phase is done when its "Done when" line is true.

| Phase | Goal | Status | Depends on |
|---|---|---|---|
| 0 | Project setup | done | - |
| 1 | Profiles, manual catalog, ranking | done | 0 |
| 2 | Live lobby and voting | done | 1 |
| 3 | BGDB, BGG and barcode scanning | done | 1; BGG token for the BGG part |
| 4 | History and ratings | done | 2 |
| 5 | Deployment to the homelab | done | 2 |
| 6 | Guest Wi-Fi access | in progress | 5, Wi-Fi adapter |

### Phase 0: project setup

- [x] Agree on scope and main decisions
- [x] Create this file
- [x] Create the GitHub repo `casa-ludica` (private at first, public since 2026-12-18)
- [x] Devcontainer that can run the app and the browser tests
- [x] App skeleton: FastAPI, SQLite with migrations, Dockerfile
- [x] Automated tests: unit/API tests and Playwright browser tests
- [x] GitHub workflow: checks on every pull request
- [x] GitHub workflow: versioned image to GHCR (`v0.1.0` published)

**Done when:** an empty app starts in the devcontainer and in its own container, and CI passes.

### Phase 1: profiles, manual catalog, ranking

- [x] Create and pick a profile, remembered on the device
- [x] Optional PIN, stored hashed
- [x] Preferences: features 0 to 5 or "no thanks", levels as a preferred amount or "don't care", plus the longest liked game
  length
- [x] Admin login with a shared password; admin can remove PINs, delete profiles and read their preferences (D131)
- [x] Login rate limit for PINs
- [x] Login rate limit for the admin password
- [x] Admin: add, edit and remove games by hand, including an uploaded box photo
- [x] Crop and turn the box photo, also later (D77)
- [x] Admin: edit the trait list, including the explanations, which tags count for each feature, and tag cleanup
  (rename, merge, delete)
- [x] Expansions attached to a base game
- [x] Ranking engine, covered by unit tests
- [x] Page to try it: choose players and limits, see the best games with reasons
- [x] Game list: search by title, tag or expansion; filter by players, length, age, complexity and features
- [x] German and English interface (every new page needs both)

**Done when:** for a chosen set of profiles and limits, the app returns a ranked list with reasons.

### Phase 2: live lobby and voting

- [x] Open a lobby with limits: players, time, youngest age, complexity (D54)
- [x] Join by QR code, short code or lobby list (D58)
- [x] Quick guests with a short preference form, with the option to save as a full profile (D58)
- [x] Live updates on all phones (members and suggestions; D55)
- [x] Top suggestions (3 by default, set per lobby), voting, new rounds and final result (D56)
- [x] Game list opened from a lobby: each game's match with the group, sortable by it, with the same notes as the
  suggestions (D52)
- [x] "Suggest" button in that list: the game joins the vote in addition to the top suggestions (3 automatic + 1
  suggested = 4 options), marked with who suggested it. A game already among the top suggestions is not shown twice,
  only marked; several people suggesting the same game add it once with all their names. Only games that fit the
  lobby's limits (otherwise the reason is shown instead of the button)
- [x] Pages for that list only if needed: with 1,000 sample games and 10 players, the whole list took 193 ms and
  773 KiB, so it comes in pages of 50 (74 ms); a collection of about 50 games stays on one page
- [x] Reconnect after a phone was locked or lost its connection (D55)
- [x] Lobby expiry after 12 hours, guest cleanup after 30 days

**Done when:** several phones can go from an open lobby to a chosen game.

### Phase 3: BGDB, BGG and barcode scanning

- [x] Title search and import from BGDB, in German and English (D69, D70)
- [x] BGG import for covers and missing data, following the [BGG rules](#bgg-rules) (D79, D80;
  tried for real with the token: all games linked, BGG covers shown, D92/D93)
- [x] Delete all BGG data with one command, in case BGG ends the license (README, "BGG data")
- [x] Barcode scanning in the browser, with typed entry as a fallback: a photo of the barcode,
  read on the server (D75)
- [x] Live barcode scanning from the camera, with the photo as a fallback (D78)
- [x] Lookup chain: local, GameUPC (with a key), BGDB, title search (D89)
- [x] Confirmed barcode matches saved locally; admin can remove one in the game's form
- [x] Tags imported 1:1 from BGG/BGDB mechanics and categories: names and kind from BGDB, complexity
  from BGDB's votes (D71); `bgg_id` is filled when a game is linked to BGG (D79). BGG's weight is
  shown next to the complexity in the admin form, not copied (D120); the admin can correct everything
- [x] Ideas from the BGG data model (seen in richengo/Board-Games-Recommender, nothing reused): best player count
  from the BGG community poll to sharpen the ranking; language dependence for English-only games
  (D81: the best count gives a small gain, much text is noted on suggestions)
- [x] Source credits and links in the interface (BGDB; BGG with "Powered by BGG", D80)
- [x] Respect request limits; show a clear message when one is reached (D74)

**Done when:** a game can be added by scanning its box with the admin's phone (D76), and the BGG
import works. Scanning: done on 2026-12-18 with an Android phone. BGG import: done on 2026-12-19,
when every game was linked to BGG (D93).

### Phase 4: history and ratings

- [x] Log each game night: date, game, players (D59)
- [x] Quick rating after the game (D60)
- [x] Use ratings and recent plays in the ranking (D61)

**Done when:** a played and rated game visibly changes later recommendations.

### Phase 5: deployment to the homelab

The infrastructure details (OpenTofu, proxy, network, firewall) are kept in the private homelab
repositories, not here.

- [x] Container definition in the homelab, following the existing service pattern (D63)
- [x] Admin password generated there and handed over as a file (`CASA_LUDICA_ADMIN_PASSWORD_FILE`)
- [x] `FORWARDED_ALLOW_IPS` set to the reverse proxy's network, so session cookies are marked
  `Secure` and the per-device login limit sees real addresses
- [x] Container memory of at least 1 GB: a 60-megapixel photo briefly needs about 750 MB
- [x] Image published to GHCR by the release workflow and pullable by the server (`v0.1.0`)
- [x] Nightly database backup, keeping 14 copies; restore tested once (D62)
- [x] Deployed: `https://ludica.villani.casa` answers from the home network, the session cookie is
  marked `Secure`, and the first nightly backup was written on start
- [x] Data survives a container replacement: the game added at 11:18 came through both the 0.3.0
  and the 0.4.0 update, the one added at 14:34 through the 0.4.0 update, with their barcodes
  (2026-12-18)

**Done when:** the app runs at `https://ludica.villani.casa` and data survives a container replacement.

### Phase 6: guest Wi-Fi access

- [x] The server joins the guest Wi-Fi in addition to its home network connection (D64)
- [x] A firewall on that connection lets guests reach only the guest reverse proxy, also when they
  try to route through the server
- [x] A separate reverse proxy for guests that only serves containers marked for guests (D67)
- [x] A public DNS record points the app's name at the server's guest address (D65)
- [x] The router's own DNS lookups go to public DNS servers instead of the home DNS server, so
  guests get the public record (D68); home devices still get the home address and ad blocking
- [x] Casa Ludica deployed and marked for guests: through the guest proxy the app answers with a
  valid certificate, every other name is refused
- [x] A phone on the guest Wi-Fi opens the app by name, with a valid certificate
- [x] From a phone on the guest Wi-Fi, other names and other ports on the server don't answer
- [ ] From a laptop on the guest Wi-Fi with a route via the server to its home address, nothing
  answers there either (the firewall is built for this, but a phone can't set such a route)

**Done when:** a guest phone reaches Casa Ludica and nothing else on the server, and a route via
the server to its home address leads nowhere.

## Waiting on

| What | Who | Needed for | Status |
|---|---|---|---|
| BGG API token: register at boardgamegeek.com/applications | Michael | Phase 3, BGG import and covers | done; games are linked and BGG covers shown |
| BGDB account and free API token | Michael | Phase 3, higher request limits | done; the token goes into the secret store for the deployment (D73) |
| GameUPC production key (by email; the address is at the bottom of gameupc.com) | Michael | Barcodes through GameUPC first (D89) | requested 2026-12-18; enter it under Admin → API keys. The client was checked again on 2026-12-21 against GameUPC's test service: lookups right (Ticket to Ride Europe, Catan first), a wrong key reported as refused |
| The official "Powered by BGG" logo file, downloaded from BGG's site (it blocks automated downloads) | Michael | Phase 3, BGG credit (D80) | done 2026-12-18; shown in place of the text credit |

## Plan

### Way of working

1. One branch and pull request per piece of work. Nothing goes straight to `main` after the first commit.
2. Add or update automated tests with each change.
3. Run the site in the devcontainer and validate the change with Playwright.
4. An independent agent reviews the PR. It gets the PR and this file, not the author's opinion of the change.
5. Fix real findings. Merge when CI passes and no blocking finding is left.
6. Update this file in the same PR.

### Architecture

| Part | Choice |
|---|---|
| Backend | Python, FastAPI |
| Database | SQLite, one file |
| Live updates | Server-sent events |
| Interface | Lightweight, mobile first, installable on the home screen |
| Scanner | Live from the camera, read in the browser with zxing-wasm (zxing-cpp compiled for the browser, D78); or a photo of the barcode, read on the server with zxing-cpp (D75) |
| Packaging | One container, versioned image on GHCR |
| Hosting | OpenTofu in the homelab repositories, behind a reverse proxy |

### Data model (draft)

| Table | Holds |
|---|---|
| `profiles` | name, optional PIN hash, guest flag (phase 2), longest liked game length in minutes (column `preferred_minutes`) |
| `sessions` | devices using a profile, as a hash of their cookie |
| `traits` | editable trait list with German and English names and short explanations |
| `preferences` | profile, trait, score 0-5 in steps of 0.5, "no thanks" flag |
| `games` | title, players, time, age, descriptions, cover, base game for expansions; source IDs in phase 3 |
| `admin_password`, `admin_sessions` | password hash if none is configured from outside, signed-in admin devices |
| `game_traits` | game, trait, strength, estimated or corrected by the admin |
| `barcodes` | EAN/UPC, game |
| `lobbies` | code, host, limits, state, round, expiry |
| `lobby_members` | lobby, profile |
| `votes` | lobby, round, profile, game or "nothing I want to play" |
| `plays` | date, game, players |
| `ratings` | play, profile, score |

### Starting trait list

Luck, planning, dice, cards, board (dropped in D105), bluffing, cooperative, direct conflict, negotiation, word/quiz, dexterity,
theme/story, complexity, fast (little waiting between turns).

Game length is a separate preference, not a trait: the longest a player likes a game to take (D117).

### Ranking

1. Remove games that break a lobby limit. Expansions can raise the player count of their base game but are never
   suggested alone.
2. Calculate each player's match from their feature scores and preferred levels. A score of 0 is ignored.
3. Average the matches.
4. Misery guard: push down games with a feature anyone marked "no thanks".
5. Adjust for past ratings and recent plays (phase 4).
6. Show the reasons and each player's match.

Weights, as built in `ranking.py`:

- Features (D48): a game has a feature when it has any of the feature's tags; it then counts as 5. Levels (D49):
  0 to 5 on the game.
- Feature part (D129): each liked feature the game has adds 0.1, up to three; a liked feature it lacks costs
  nothing, so liking dice as well never lowers a card game. For a player who likes features, the rest of the
  match (levels, length, own ratings) is scaled to 0.7, so the match stays 0 to 1.
- Must haves (D130): "Unbedingt" counts like a like when the game has the feature; each one it lacks costs 0.1 of
  that player's match (never below 0). It never moves a game below the line, and in a group it is averaged like
  the likes.
- Level part: each preferred level counts once, 1 when the game is at that level, 0 when it is 5 away. For little
  waiting (fast) only less than preferred costs (D118).
- Without any levels, length or ratings, that part of the match is 0.5 (for a player with likes, 0.35 before the likes).
- A longest length counts for 20% of the match: full up to that length, then the liked length divided by the
  game's typical length (D117). Shorter games never lose points.
- A game with a "no thanks" feature, or 4 or more above anyone's preferred level (D50; not for little waiting, D118), comes after every other
  game, however much the others like it. It stays on the list, below a line.
- Each such feature costs the group 0.2 (twice what a like gains one player; likes are averaged over the group, refusals are not; D129), each such level 0.75, so games below the line are ordered too. Each counts once, however
  many players are unhappy with it; different ones add up.
- The page shows the group's average match in percent. Players who dislike something in a game show "no thanks"
  instead of their match.
- Expansions also have to meet the time and age limits. A game without a complexity value counts as simple.
- Expansions are used when the player count needs them; the smallest one that is enough is named.

### Voting

1. Everyone sees the same top suggestions (3 by default, the lobby can set 1 to 20) and picks a favorite or
   "nothing I want to play".
2. If at least half choose "nothing I want to play", the next games appear, as many as before. Rejected games stay out for that lobby.
3. Otherwise the game with the most votes wins. Ties go to the better match.
4. After 3 rounds, the best-voted game so far wins.

### Data sources

Checked on 2026-12-17.

| Source | Use | Findings |
|---|---|---|
| theboardgamedb.com (BGDB) | Main data source | Tested. No key needed to read. German text, players, time, age, complexity, mechanics, categories. 50 game lookups/week without a token, 250 with a free one; barcode lookups count too. Best player count was empty for Catan. |
| BoardGameGeek (BGG) | Fallback, covers | Token required since autumn 2025 (confirmed on 2026-12-18: 401 without one). Free for non-commercial use. Approval time unknown. |
| GameUPC | First barcode lookup (D89) | Maps barcodes to BGG ids and names, with a confidence per suggestion (its links to BGG's pictures are not used, D91); a match counts as verified after two matching votes. Production keys only by email (the API description says so); no published terms or prices; "100 new UPCs per day". Tested 2026-12-18 with the public test key on the 18 barcodes in the app: 2 verified, 15 right as first suggestion, 1 unknown (Codenames). The test database is shared and wiped now and then, so the app never uses it. |
| brettspiele.digital | Not used | German archive, no API found. |
| luding.org | Not used, possible link target | Review database, no API found. |
| spielbox / industry database | Not used | 2017 announcement, no public API found. |
| TCGAPIs | Not used | Built on BGG IDs, only 100 free credits. |

Terms to follow:

- **BGDB:** CC BY-NC 4.0 for data and texts. Credit "Data from theboardgamedb.com" with a link. Covers may only be
  shown in an app from the paid Starter plan up, so we don't use them. No bulk copying.
- **BGG:** see below.

#### BGG rules

From the [BGG XML API terms](https://boardgamegeek.com/xmlapi/termsofuse), as provided by Michael on 2026-12-17.

| The terms say | What we do |
|---|---|
| Strictly non-commercial use | No ads, payments or sale of data |
| Data may not be modified | Store BGG data as received. Keep our corrections and trait scores in separate fields. Don't translate or shorten stored BGG texts, and don't crop or edit BGG covers |
| Credit BoardGameGeek by name in all uses | Name BGG on every page that shows its data |
| "Powered by BGG" logo, linked to BGG, for public-facing uses | Show it, even though the app is private |
| No AI or LLM training with BGG data | Trait scores come from fixed rules |
| BGG can end the license at any time | Record the source of each field, so BGG data can be deleted |
| Don't disturb BGG's servers | Server-side requests only, spaced out, results stored |

The terms allow us to "reproduce and display" data but don't mention how long it may be stored.

## Decisions

Add new decisions at the end. If one changes, mark the old one "replaced by Dxx" instead of deleting it.

"Michael" means chosen directly. "Default" means proposed as an assumption with no objection so far.

| ID | Date | Decision | Why | By |
|---|---|---|---|---|
| D01 | 2026-12-17 | Name: Casa Ludica, `ludica.villani.casa` | Short, Italian, matches the domain | Michael |
| D02 | 2026-12-17 | Profiles stored on the server: name plus optional PIN | Works on any phone, with protection for those who want it | Michael |
| D03 | 2026-12-17 | Rank by average match with a misery guard | One person shouldn't be stuck with a game they dislike | Michael |
| D04 | 2026-12-17 | Preference 0 means "don't care" | Scores express what people like | Michael |
| D05 | 2026-12-17 | Separate "no thanks" per trait | With D04, the misery guard needs another way to see dislikes | Michael |
| D06 | 2026-12-17 | BGDB as main data source, BGG as fallback | BGDB is open, has German text and worked in a test | Default |
| D07 | 2026-12-17 | Covers from BGG or own photos | BGDB's free plan doesn't allow showing its covers in an app | Michael |
| D08 | 2026-12-17 | Top 5 (number replaced by D47), then everyone picks a favorite or "nothing I want to play" | Quick, and the group can reject the list | Michael |
| D09 | 2026-12-17 | New round when at least half reject the list, at most 3 rounds | One picky person can't stall the evening | Michael |
| D10 | 2026-12-17 | Interface in German and English | Follows the phone's language, with a switch | Michael |
| D11 | 2026-12-17 | Play history and quick ratings | Recommendations improve and vary over time | Michael |
| D12 | 2026-12-17 | Own repo, image on GHCR | Tests and versioned releases; Renovate handles updates | Michael |
| D13 | 2026-12-17 | Guests reach the app through a separate path that serves nothing else (refined by D66, D67) | The usual way in would expose every other home service | Michael |
| D14 | 2026-12-17 | Quick guests, deleted after 30 days unless saved | Keeps the profile list clean | Michael |
| D15 | 2026-12-17 | Guest Wi-Fi comes last (connection decided in D64) | The guest network is cut off from the home network; the app doesn't depend on it | Default |
| D16 | 2026-12-17 | Python, FastAPI, SQLite, server-sent events | SQLite was required; the rest is small and fits live lobbies | SQLite: Michael, rest: default |
| D17 | 2026-12-17 | One shared admin password, kept in the homelab's secret store | Matches the other services | Password: Michael, secret store: default |
| D18 | 2026-12-17 | Lobbies expire after 12 hours | Keeps the lobby list clean | Default |
| D19 | 2026-12-17 | Work runs without Michael in the loop | Progress doesn't wait for approvals | Michael |
| D20 | 2026-12-17 | Every PR is reviewed by an independent agent before merging | A second look, not anchored on the author's view | Michael |
| D21 | 2026-12-17 | Every PR is validated with Playwright against the running site | Catches what unit tests miss | Michael |
| D22 | 2026-12-17 | Devcontainer, workflows and automated tests are part of project setup | Same environment locally and in CI from the start | Michael |
| D23 | 2026-12-17 | Repo under `michvllni`, not `vllni` | Requested | Michael |
| D24 | 2026-12-17 | CI runs on GitHub's runners, inside the devcontainer | Same environment as local work; the homelab's own runners stay out of reach of this repository | Default |
| D25 | 2026-12-17 | Browser tests run in Chromium and WebKit at two phone sizes and one desktop size | iPhones use WebKit | Default |
| D26 | 2026-12-17 | BGG data is stored unmodified, with our own changes kept separately | Required by BGG's terms | Default |
| D27 | 2026-12-17 | The language is remembered per device, not per profile | Follows the phone's language, also before a profile is chosen | Default |
| D28 | 2026-12-17 | After 5 wrong PINs, a profile can't be opened on new devices for 5 minutes | Slows down guessing; devices already using the profile keep working | Default |
| D29 | 2026-12-17 | Changing a PIN signs out the profile's other devices | Otherwise an unwanted device would stay signed in | Default |
| D30 | 2026-12-17 | The 0 is shown as a "Mir egal" / "Don't care" button; it is still stored as 0 (replaced by D34) | Clearer than a number | Michael |
| D31 | 2026-12-17 | Each trait has a one-sentence explanation on the preferences page | Names alone are ambiguous | Michael |
| D32 | 2026-12-17 | Short is up to 45 minutes, medium up to 90, long anything above (replaced by D36) | Players need to know what they choose; the ranking uses the same limits | Default |
| D33 | 2026-12-17 | The PIN has its own page, separate from the preferences | Saving the PIN used to discard unsaved preferences | Default |
| D34 | 2026-12-17 | Preferences use a slider from 0 to 5 in steps of 0.5; 0 is shown as "Mir egal" / "Don't care" | Requested | Michael |
| D35 | 2026-12-17 | "No thanks" stays as a switch next to each slider | 0 already means "don't care" (D04), so a dislike needs its own control (D05) | Default |
| D36 | 2026-12-17 | Preferred game length is a slider: any, then 15 to 180+ minutes in steps of 15 | Slider requested; minutes are clearer and more precise than short/medium/long | Slider and steps: Michael, range: default |
| D37 | 2026-12-17 | The admin password comes from an environment variable or file; without one, it is chosen at the first start | Requested | Michael |
| D38 | 2026-12-17 | Choosing the password needs a setup code from the container's log | Otherwise any guest could claim the admin area first | Default |
| D39 | 2026-12-17 | Complexity is only a trait (0-5), not a separate field | One number to maintain; the lobby limit will use it too | Default |
| D40 | 2026-12-17 | Photos are scaled to 1000 pixels and stored without metadata | Phone photos contain the place they were taken | Default |
| D41 | 2026-12-17 | Wrong admin passwords are limited per device (5 in 5 minutes) and in total (50) | A guest can't lock out the admin | Default |
| D42 | 2026-12-17 | "No thanks" costs three quarters of the trait's strength in the group score, counted once | With half, two fans of a trait still outweighed one person who dislikes it; this pushes the game below neutral ones without hiding it | Default (replaced by D45) |
| D43 | 2026-12-17 | Browser tests run each phone in its own engine (iPhone in WebKit, Pixel in Chromium) and the desktop once | Halves the test time with the same coverage of engines and screens | Default |
| D44 | 2026-12-17 | Without a given player count, suggestions assume the chosen people, but at least two | A game night has at least two players | Default |
| D45 | 2026-12-17 | A game with a "no thanks" trait at strength 3 or more comes after all games without one; weaker ones cost points | With weighting alone, three fans outweighed one person who dislikes the trait | Michael |
| D46 | 2026-12-17 | Anyone can see any profile's "no thanks" traits on the suggestions page | It is meant for choosing together; PINs protect editing, not viewing | Default |
| D47 | 2026-12-18 | Show 3 suggestions by default; the number can be set per session (1 to 20) | Owner's request: fewer choices make deciding quicker | Michael |
| D48 | 2026-12-18 | Games get tags named exactly like BGG mechanics and categories, simply present or not; players rate a short list of features (dice, cards, board, cooperative, bluffing, negotiation, words & quiz, dexterity), each standing for a group of tags | Simple to manage and imported 1:1 later; profiles stay short. Existing strengths of 3 or more became the feature's main tag (board has none and needs picking by hand) | Michael |
| D49 | 2026-12-18 | Levels (complexity, luck, planning, little waiting, direct conflict, theme & story) stay 0–5 on games; players choose a preferred level or "don't care" instead of liking or refusing them | "No thanks" to complexity hit nearly every game; a preferred level says what the player wants. Existing answers moved over: "no thanks" became level 0, a liking became that level | Michael |
| D50 | 2026-12-18 | A game with 4 or more above anyone's preferred level moves below the line, like a refused feature; too little only lowers that player's match | Levels replaced "no thanks" for amounts; counting "too little" as well put nearly every game below the line | Michael |
| D51 | 2026-12-18 | The game list searches titles, tags and expansion titles (every word has to match, without accents or case) and filters by players (counting expansions), length, youngest age, complexity and features (all ticked ones required); filters live in the address | Browsing the whole collection; addresses can be bookmarked or shared | Michael (request), details by default |
| D52 | 2026-12-18 | In a lobby, the game list shows each game's match and lets anyone suggest a game for the vote, shown in addition to the automatic ones (Michael: 3 automatic + 1 suggested = 4 options); pages only if calculating takes more than about 200 ms | Michael's request; ranking 50 games for 10 players takes milliseconds, so pages are likely unnecessary | Michael (request), details by default |
| D53 | 2026-12-18 | Admins edit properties: names, explanations, order, tags per feature; add and delete properties (deleting takes preferences and values along); a property's kind can't change; complexity can't be deleted | Changing the kind would make stored values meaningless; the lobby's complexity limit needs complexity | Default |
| D54 | 2026-12-18 | Anyone with a profile opens a lobby and gets a 4-letter code without I and O; whoever opened it changes the limits and closes it (admins can close any lobby too: D132) (after a question); if they leave or their profile is deleted, whoever has been there longest takes over, and a lobby nobody is left in closes; closed and expired lobbies are deleted when the next one opens; without a set number of players, everyone in the lobby counts, at least two; joining needs a profile until quick guests exist | Easy to read out across a table; one person steers, everyone else just joins | Default |
| D55 | 2026-12-18 | Live updates: each lobby has a version number raised on every change; pages listen with server-sent events (checked once a second, reconnect after 5 minutes or a lost connection) and reload only the changing part; a page that comes back into view reloads it too | One server process and SQLite need no message broker; a locked phone catches up when it is unlocked | Default |
| D56 | 2026-12-18 | Whoever opened the lobby starts the vote; the games of a round are fixed then, and limits wait until "Vote again"; a round ends when everyone in the lobby has voted, or earlier when the host ends it (needs one vote; "half" counts the votes cast); a vote sent from a page of an earlier round is refused; a round whose games were all deleted gets the next games; votes can change until then and stay hidden until the end, only who has voted shows; leaving takes the vote along; after the last round, or when no further game fits, the game with the most votes in any one round wins, ties to the better match, and without any game votes the best match of the first round | Keeps everyone on the same games, avoids following the crowd, and always ends with a game | Default |
| D57 | 2026-12-18 | Only people in the lobby suggest games, and only games within its limits; a suggestion made during a vote joins the current round at once, games from earlier rounds can't come back; a suggestion can be taken back until the vote starts, and goes when its author leaves before then; "Vote again" clears all suggestions; the list sorts by match (or title) and keeps the search when suggesting | Owner's request (D52) with the details chosen by default: rejected games stay out, and a new vote starts fresh | Michael (request), details by default |
| D58 | 2026-12-18 | Each lobby shows a QR code of its address (made on the server with segno, BSD licence); someone without a profile joins from the lobby page with "I have a profile" (back to the lobby afterwards) or as a guest: a name plus "I like it / don't care / no thanks" for each feature; guests are marked in the profile list, are deleted 30 days after they were made unless they keep their profile on "My preferences", and the cleanup runs at start and whenever a lobby opens | Joining in seconds at the table; the guest answers fill the same preferences a full profile has | Default |
| D59 | 2026-12-18 | A play is logged when the host presses "We're playing it" on a lobby's result: the winning game, today's date and everyone in the lobby; once per result | The vote's result isn't always played; one press is enough at the table | Default |
| D60 | 2026-12-18 | Everyone who played rates the play with 1 to 5 stars, right on the result screen or later under "My plays"; a new rating replaces the old one | Quick at the table, and possible the next day | Default |
| D61 | 2026-12-18 | A player's average stars for a game make up 30% of their match with it; a game played by someone in the group in the last 14 days costs up to 0.1 of the group score, in proportion to how many played it, and is marked "Played recently by …" | Liked games come back, but not every week; the match percentage still says how well a game suits the group | Default |
| D62 | 2026-12-18 | The app backs up its own database: an hourly check writes one copy a day to `backups/` with SQLite's backup API and keeps 14 | Works the same in any deployment, needs no cron job on the host, and the copy is consistent while the app runs | Default |
| D63 | 2026-12-18 | In the homelab, the container runs as the user that owns the data folder instead of the image's 10001; the admin password is generated by the deployment and handed over as a file; the proxy's network is trusted for forwarded headers | Matches the other services there; a fresh bind mount belongs to that user | Default |
| D64 | 2026-12-18 | The server reaches the guest network over Wi-Fi (a USB adapter), keeping its connection to the home network | No cable to run; the home network keeps working as before | Michael |
| D65 | 2026-12-18 | Guests find the app through a public DNS record pointing to the server's private guest address; IPv4 only | Guest phones don't ask the home DNS server directly (but the router passed their lookups on to it until D68); an IPv6 address there would follow the provider's prefix and go stale | Michael (DNS record), Default (IPv4 only) |
| D66 | 2026-12-18 | (Replaced by D67) A guest entry point on the main reverse proxy | | Default |
| D67 | 2026-12-18 | Guests go through a second reverse proxy that only listens on the guest address, is only connected to a separate container network, and only serves containers marked for guests | A network boundary instead of configuration; the main proxy stays unchanged, and another guest service only needs the network and the mark | Michael |
| D68 | 2026-12-18 | The router asks public DNS servers instead of the home DNS server; home devices keep asking the home DNS server directly | Guests ask the router, and the home DNS server answers every name in the domain with the home address, which guests can't reach. It can't tell guests apart, because their queries all come from the router. Guests lose ad blocking; a small DNS forwarder on the guest address would keep it, at the cost of one more container | Michael |
| D69 | 2026-12-18 | An import only fills in the "Add game" form; the admin checks it and saves | Nothing from outside lands in the catalog unseen, and the levels still need a person | Default |
| D70 | 2026-12-18 | Imports use BGDB's German names and texts; the English text goes into the English description. The title is the plain name when BGDB lists it in German ("Catan", not "Catan – Jubiläumsausgabe"); the other names are offered while typing | The house speaks German; BGDB's main German name is sometimes one edition's | Default |
| D71 | 2026-12-18 | Complexity is filled in from BGDB's members' votes, rounded to half points, when at least 3 voted | Its 1-to-5 scale matches ours closely enough; with fewer votes it is noise | Default |
| D72 | 2026-12-18 | BGDB descriptions are kept exactly as received, including invisible characters they contain. Names and tags with characters that can't be shown are left out | The invisible characters look like a mark that traces copies; removing it could look like hiding the source. The credit is shown anyway | Default |
| D73 | 2026-12-18 | The app reads the BGDB token from a mounted file (or a variable). This repo and its CI never hold it: tests use a fake BGDB. The deployment keeps it like its other secrets (a secret of the private deployment repo, stored in the secret store) | Fewer places to leak it | Default |
| D74 | 2026-12-18 | BGDB answers are kept in memory: searches and unknown barcodes 5 minutes, games and known barcodes a day, at most 500. Over a limit, nothing is asked until BGDB's wait is over; the page says how long to wait and offers entry by hand | BGDB asks for this caching; reopening a form then costs no lookup | Default |
| D75 | 2026-12-18 | (Updated by D78.) Barcodes are scanned by taking a photo, which the server reads (zxing-cpp, Apache 2.0); no live video scanning for now | Safari on the iPhone can't read barcodes in the browser by itself; a reading library in the page would add about 1 MB of script. A photo works the same on every phone. On phones the button opens the camera directly, so an older photo can't be chosen; typing the digits covers that. One photo is read at a time. Live scanning can come later for browsers that read barcodes themselves | Default |
| D76 | 2026-12-18 | Scanning is tested on a real Android phone only; Safari on iPhone is covered by the WebKit browser tests | Only the admin scans, and the house has no iPhone | Michael |
| D77 | 2026-12-18 | Own box photos can be cropped and turned in the game form, when chosen and later; it happens in the browser, which then sends the edited picture. BGG covers are never cropped or turned | Phone photos are often sideways or show the table around the box. BGG's terms forbid editing its covers (see BGG rules); a BGG cover can be replaced with an own photo | Michael (cropping and turning); BGG part by the terms |
| D78 | 2026-12-18 | Barcodes can be scanned live from the camera, read in the page by zxing-wasm 3.1.9 (MIT, with zxing-cpp under Apache 2.0) in every browser, and not by the browser's own barcode reader. The reader (about 1 MB) is kept in this repo and only fetched when the camera is opened; the photo button stays as the fallback. This updates D75 | Michael asked for live scanning and whether it works in Firefox. Firefox and Safari have no barcode reader of their own; one reader everywhere reads the same as the server and is tested in Chromium, WebKit and (once) Firefox. Served from the app, never from a CDN | Michael (live scanning); reader by default |
| D79 | 2026-12-18 | BGG data is kept apart: BGG's answer per game as received, its cover and small cover as received, and BGG's ids on tags. Lists show the small cover. Deleting all BGG data also clears it from the app's database backups. Nothing is copied into our own fields; pages show BGG's cover, minimum age and English description only where ours are missing, plus BGG's best player count and language dependence, always named as BGG's. The admin links a game by searching BGG by title (BGDB answers have no BGG id). Requests are spaced 5 seconds apart | Follows the BGG rules: data unchanged, credited, and deletable with one command; our own corrections always win. BGG asks not to burden its servers, and linking is rare | Default |
| D80 | 2026-12-18 | BGG is credited on every page once any game is linked ("Some covers and details come from BoardGameGeek. Powered by BGG", linked to BGG), and on each linked game's page with a link to the game on BGG. The credit shows BGG's "Powered by BGG" logo, unchanged and linked to BGG, on a white backing in dark mode since its text is dark (updated 2026-12-18, when Michael provided the file; a text credit stood in before) | BGG's terms ask for both; BGG's pages refuse automated downloads, so the logo can't be fetched here | Default |
| D81 | 2026-12-18 | In the ranking, a game BGG's community voted best for exactly the group's player count (at least 10 votes) gains 0.05, and the suggestion says so; counts that need an expansion never gain, since BGG's poll lumps them together. Games BGG's language poll rates as text-heavy (extensive text, or unplayable in another language) are only noted on suggestions, not moved; there is no "little text" filter | The gain decides close calls without outweighing what players like. Nobody knows which language the copy on the shelf is in, so text alone shouldn't move a game; a filter for groups with guests who don't read the language can come if it is missed | Default |
| D82 | 2026-12-18 | The BGDB and BGG keys can also be entered in the admin area ("API keys"). A saved key wins over the server's setting (secret file or variable) and works at once; removing it brings the server's back. Saved keys are never shown again, only where the key in use comes from. They are stored in the database and so in its backups. "Delete all BGG data" also removes a saved BGG key | Changing a key shouldn't need a server change and a redeploy; the server setting stays as the fallback | Requested by Michael; details are a Default |
| D83 | 2026-12-18 | A JSON API at `/api/v1` reads, adds and changes games, also from a BGDB id; Claude uses it to fill in games Michael names. One key, created in the admin area, shown once and kept only as a hash; replacing or turning it off ends the old one. Wrong keys are limited to 20 per 5 minutes per address. No deleting, covers or BGG linking through the API | Michael wants to hand over entering games. Deleting and pictures stay in the admin area, where they can be checked | Requested by Michael; scope is a Default |
| D84 | 2026-12-18 | Two more levels: communication and creativity, since most game boxes rate them. Existing games get no value; like every level, a game without one counts as 0 for players who chose a preferred level, so they should be filled in (through the API) before players start using the new levels | Box ratings can be copied directly; the API fills them in for existing games | Requested by Michael; descriptions are a Default. (Updated by D86: games without a value are skipped, not counted as 0.) |
| D85 | 2026-12-18 | Direct conflict and theme are features from tags instead of levels. Conflict: Take That (main), Player Elimination, Fighting. Theme: Thematic (main; not a BGG tag, set by the admin or the API), Storytelling, Narrative Choice / Paragraph, Adventure. Games rated 3 or more get the main tag; a player's preferred level becomes a liking of the same size, 0 becomes "no thanks" | Michael: game boxes never rate them, unlike communication and creativity. Tags say plainly whether a game has them | Requested by Michael; the tags are a Default |
| D86 | 2026-12-18 | A game's level can be "not rated" (a checkbox next to its slider, ticked until the slider is moved), apart from 0, "not at all". The ranking skips levels a game wasn't rated for. Migration 20 removes the zeros saved so far, since the form used to save every untouched slider as 0 | Michael: a 0 the admin never chose must not count against a game; the form implied "not at all" for untouched sliders | Requested by Michael |
| D87 | 2026-12-18 | A Claude Code skill, `rate-games`, rates games: it researches each game (the box's own player-type ratings first, then BGG weight, mechanics and reviews), proposes every level with its source or "not rated" when nothing supports a value, proposes tags for conflict, theme and the other features, and sends them through the API only after Michael agrees. It reads the key from an env file (default `~/.config/casa-ludica/api.env`) through a small helper that never prints the key. The API gains `GET /features` and `GET /tags`, so the skill uses the tags that exist | Michael wants to hand over rating games; box ratings keep the collection on one scale. An env file keeps the key out of commands and chat | Requested by Michael; the research order, the mapping of box labels and the default file path are a Default |
| D88 | 2026-12-18 | The API key page has buttons to copy a new key and to copy it as env-file lines (address and key). "Create a new key" became "Rotate the key" and asks first, since the old key stops working at once. Without a clipboard the text is shown selected for Ctrl+C | Michael asked for copy and rotate buttons; the env lines are what the skill reads | Requested by Michael; the env-file button and the question are a Default |
| D89 | 2026-12-18 | (Covers and thumbnails replaced by D91) Barcodes go to GameUPC first, then to BGDB when GameUPC is off, knows nothing or fails; only with an own production key (server setting or Admin → API keys), never the public test key. The admin picks from GameUPC's suggestions (a verified match is the only one shown), then the BGDB entry for the details or enters them by hand. The choice is kept per game (`upc_matches`): its BGG id, and BGG's cover and small cover from the suggestion, shown where the game has no own photo or BGG link. These are BGG data: credited to BGG and removed by "delete all BGG data". The match goes with its barcode: removing the barcode from the game removes it, and the game form can remove a wrong one. Keeping a choice sends it to GameUPC as a vote, with an id derived from the key. Suggestion thumbnails on the find page are fetched by the server, only for pictures GameUPC suggested (BGG rules: server-side requests only). BGG's covers come this way without a BGG key, since GameUPC links them; they follow the BGG rules all the same | GameUPC knew 17 of the 18 barcodes BGDB mostly didn't; its covers spare taking photos. The test key reaches a shared database anyone can write to | Requested by Michael (GameUPC first, no test key, BGDB as fallback); voting, the thumbnails, removing a match and storing covers as BGG data were a Default (pictures replaced by D91) |
| D90 | 2026-12-18 | The API keys page says, in a section closed by default, what each key is for and where it comes from (GameUPC: by email, the address is at the bottom of gameupc.com and not repeated here; BGDB: a free account, then theboardgamedb.com/account/api; BGG: "Applications", approval takes a week or more). The footer credits BGDB always, GameUPC when it has a key or kept matches, and BGG (with its logo) when it has a key or data | Requested by Michael | Requested by Michael; showing a credit only for services in use is a Default |
| D91 | 2026-12-18 | GameUPC's matches keep only the BGG id; no pictures from GameUPC's links to BGG are fetched, shown or stored, and the 0.7.0 ones are removed on start. With a BGG key, a kept match links the game through BGG's API, which brings the cover under BGG's terms; the link is checked when stored, so "delete all BGG data" or a link by hand meanwhile win. Without a key, the id finds the game again on the next scan, links to its BGG page, and once a key is set the game form links it in one click. A verified match searches BGDB by its name at once | GameUPC's pictures are BGG's: using them without BGG's API and terms would be a licensing gap | Michael (BGG only directly, GameUPC's name for BGDB); the details are a Default |
| D92 | 2026-12-19 | The API can search BGG and link or unlink a game (`/api/v1/bgg/search`, `/api/v1/games/{id}/bgg`), through the server's BGG client like the game form, so BGG's rules hold (spaced out, server-side, stored apart); games in the API show their BGG link | Linking the whole collection, and new games from the rate-games skill, needs no admin session or server login | Michael |
| D93 | 2026-12-19 | BGDB's odd tag names (lower-case doubles like "cooperative board game", cut-off ones like "Polic", "Party" for BGG's "Party Game") are imported as the BGG tag they mean, or left out (`importer.TAG_ALIASES`). The existing games were cleaned up through the API | The doubles split features and searches; the cut-off ones mean nothing | Michael |
| D94 | 2026-12-19 | A game's page lists its levels in the levels' own order (Admin → Levels), not by value, like the game form and the API | Every game reads the same way, so games compare at a glance | Michael |
| D95 | 2026-12-19 | The game list shows each game's levels as six small bars (0–5) in the levels' own order, in the accent colour, with a legend above the list and every value as hover text and in one screen-reader label; an unrated level is an empty dashed track, not a zero | Games compare at a glance while scrolling. Bars read more reliably than a spider chart at this size | Michael (indicator in the list); bars over a spider chart are a Default |
| D96 | 2026-12-19 | The find page's title search starts BGG's search next to BGDB's without waiting for it; the form for a chosen hit remembers it, and once the game is saved a background job waits up to 30 s for BGG's answer and pairs the hit with a BGG game only when exactly one fits: one of its names (German or original, ignoring case and punctuation), the same kind and the same year, no game here holds it, and BGG's answer wasn't cut off at 30 results. A missing year means no pair. The same search runs only once at a time, and at most 3 wait for BGG. It then links the game, unless it was linked meanwhile. No page waits for BGG. Nothing on the page says where data comes from; a game without a pair is linked by hand on its edit page as before | The admin doesn't care where data comes from; most games now get BGG's cover without a step. Unsure pairs (editions, remakes) are left alone rather than guessed | Michael (search both at once, keep it lean); the pairing rule is a Default |
| D97 | 2026-12-19 | The form for a game chosen from a title search shows the BGG cover it will get, as soon as the server has paired it: a script asks for it, so the form never waits; nothing shows without a clear pair. Saving then links that same pair. A cover request takes 25 s at most and joins only tracked searches; a game without a year asks nothing; the picture isn't kept in memory (the browser keeps it) | Seeing the cover before saving confirms the match at a glance | Michael (show the cover when selecting) |
| D98 | 2026-12-19 | Pairing (D96) no longer uses the find page's query: the form for a chosen BGDB game starts BGG's exact-name searches for its original and its own title, so broad titles like "Wave" don't cut the game off; this also pairs games found by barcode through BGDB. On "Find on BoardGameGeek" and in the API, a title in quotes ("…", „…“, «…») searches that exact name, and the page and the API show 30 results at a time (the API with `page`), a page past the end showing the last (BGG sends them all at once; up to 500 are kept) | Broad titles got cut off at 30 results, both for pairing and by hand | Michael (exact search via quotes and paging) |
| D99 | 2026-12-19 | The game form marks its required fields (title, players and minutes, at least and at most) with an asterisk in the accent colour, explained by "* Required" at the top; the asterisk is hidden from screen readers, which announce the fields' required attribute instead | It wasn't clear which fields must be filled in to save | Michael (asterisks on required fields) |
| D100 | 2026-12-19 | The game list always says how many games it shows: "26 games", or "3 of 26 games" when searched or filtered | The size of the collection was only visible while filtering | Michael (show the number of games) |
| D101 | 2026-12-19 | Waiting is shown and refusals are explained: buttons and links that look something up or save say so ("Searching…", "Loading…", "Saving…", with a small turning ring) and can't be used twice; the add form says "Looking for a cover…" until BGG's cover is there or isn't. The game form checks itself before sending and lists every problem at the top, each linked to its field and repeated under it (missing, too small or large, not a whole number, at most before at least); the server does the same with everything it refuses, not only the first problem | It was unclear whether the page was still working and why saving failed; the browser's own bubbles are easy to miss on phones | Michael (feedback while querying, say why saving fails) |
| D102 | 2026-12-19 | Games can be lent to someone with a profile: the admin lends and takes back on the game page; the game list and page say who has it, the borrower's own page lists it; lent games aren't suggested and don't show in lobbies (a vote's games and its winner stay). Loans are kept after the return for a later history; a guest with a lent game isn't removed, and a profile with one can't be deleted. Who has a game is shown to everyone, like names in lobbies: the app is only on the home and guest network | To know who has which game, and not to suggest a game that isn't on the shelf | Michael (flag lent games via the profile) |
| D103 | 2026-12-19 | The game list sorts by title or by any level, most or least first (unrated games last, equal values by title; the sorted level's bar is darker), and shows a list or tiles; the view is remembered on the device in a cookie | To browse the shelf by what the evening calls for | Michael (sort by the properties; tile view) |
| D104 | 2026-12-19 | Guests can fill in their preferences before a visit on a page on GitHub Pages (welcome.ludica.villani.casa), built from the app's templates, texts and traits by a workflow. The page has no server: the answers go into a link to /welcome after the "#" (never sent to GitHub) and are kept in the guest's browser. Opened at our place, /welcome shows them and makes a guest profile, or saves them into the profile the phone already uses. On our Wi-Fi the Pi-hole wildcard sends the page's name to the homelab, where Traefik forwards it to the app's new-profile form | Guests arrive with their profile ready, without opening the app to the internet or storing their answers anywhere else | Michael (send the page to future guests; GitHub Pages; custom domain) |
| D105 | 2026-12-19 | Every answer has one meaning: -1 is "no thanks", 0 "don't care". Features are three buttons (like 1 / don't care 0 / no thanks -1; four since D130, must have 2); each level is one slider: far left "no thanks", then "don't care" (where it starts), then the level wanted 0.5–5 (whole steps 1–5 since D106). The board feature is gone. | A game has a feature or not (the tags decide), so a liked feature's 3.5 versus 4 told the ranking nothing, and 17 sliders plus checkboxes were too many for a phone. One column per answer (`preferences.choice`, `level_preferences.level` = -1 or 0.5–5, whole steps since D106; no row = don't care) instead of a score plus a flag. A level refused counts like a refused feature from 2 on (more than a little: note and a penalty for its amount, 3 or more below the line); for the match the wanted level is then none, so a little of it only lowers that player's match. Migration 0024 converts (likes → 1, level 0 → -1) and deletes "board", which almost every game has. No profiles existed yet, so forms and guest links accept only the new values. |
| D106 | 2026-12-19 | A player's level is a whole step: -1 no thanks, 0 don't care, 1 to 5. | A native slider has evenly spaced stops, so "no thanks" at -1 with half steps put a meaningless -0.5 stop between it and "don't care". Half steps add nothing to a wish ("about 3"). Games keep their half-step ratings; the match still measures the distance. Migration 0025 rounds half levels up (2.5 becomes 3). |
| D107 | 2026-12-20 | A feature's buttons read No thanks, Don't care, I like it, left to right. | The same order as the level sliders (no thanks at the far left, more to the right), so both kinds of answer read the same way. |
| D108 | 2026-12-20 | Sorting is two fields: what to sort by (one entry each: match on the lobby page, title, every level) and the order (descending/ascending). Changing either shows the list right away. The lobby's game page sorts by levels too. The footer links to My preferences and Lobbies as well. | One long list with "most first" and "least first" for every level was hard to scan on a phone. Without an order in the address, titles go A–Z and everything else descending, so a plain choice does what people expect. Without JavaScript the search button still sorts. |
| D109 | 2026-12-20 | Hardening after a security review of the guest import (/welcome): every page, file and API answer forbids framing (CSP frame-ancestors 'none', X-Frame-Options DENY), sends Referrer-Policy same-origin and nosniff; at most 20 new profiles per address in 10 minutes across /welcome, /profiles and lobby guests, a taken name not counted (CASA_LUDICA_NEW_PROFILES, raised for the browser tests); /welcome reads at most 64 KB; the answers need v to be the number 1; the welcome preview shows only answers and minutes the server keeps. The review found no way for a link alone to write anything, take over a profile or run script. | A same-site page (any *.villani.casa, including the guest page on GitHub Pages) could otherwise frame "fill into mine" with the session cookie; a script on the network could fill the profile list. |
| D110 | 2026-12-20 | The admin can keep a guest profile for good (Admin → Profiles → the guest → "Keep the profile for good"), the same as the guest's own "Keep my profile". | A guest who comes again may not have kept the profile themselves; until now only deleting was possible. |
| D111 | 2026-12-20 | The API manages tags and features: `PATCH /api/v1/tags/{id}` renames (another tag's name merges the two, as in Admin → Tags), `DELETE /api/v1/tags/{id}` deletes and takes the tag off its games, refused (409) while a feature counts it; `PUT /api/v1/features/{slug}/tags` sets a feature's tags and main tag. `GET /api/v1/tags` gives each tag's id and features. Saving a feature in Admin → Features now keeps its main-tag mark (it was dropped before). | The tag clean-up and feature set-up could only be done by hand in the admin area; scripts and the rate-games skill can now do it, with the user's agreement. |
| D112 | 2026-12-20 | The API lends games (`GET /api/v1/loans`, `POST`/`DELETE /api/v1/games/{id}/loan` with the borrower's profile name), reads and records plays (`GET /api/v1/plays`, `POST /api/v1/plays` with players by profile name and an optional past date), and reads and replaces covers: `GET /api/v1/games/{id}/cover` serves the stored file (own photo first, `?source=own|bgg`) without asking BGG; `PUT` takes a JPEG, PNG or WebP body up to 25 MB, processed like the form's photo; `DELETE` removes the own photo. A game's answer says who has it, how often and when it was last played, and whether BGG's cover is stored. Profiles and preferences stay out of the API. | "Who has Azul?", "record tonight's game", a box photo from the chat as the cover, or BGG's stored cover to read a box's info panel, without the admin area or another BGG request. Other people's preferences are not game data. |
| D113 | 2026-12-20 | Tags no game has and no feature counts are removed by themselves: after a game is saved (form or API) or deleted, and after a feature's tags change or a feature is deleted. Migration 0026 removes the ones left so far, including the starter tags of a new collection that no game uses; a feature's tags always stay. Not a database trigger: saving a game removes its tag links before adding them again. | Imports and edits left tags behind that only filled the tag lists; cleaning up by hand was a chore. Tags come back with the next import or game that has them; one made again by hand or through the API counts as a mechanic, only an import knows categories. The API links a game's tags by name, so a tag removed by a parallel save is made again rather than left off. |
| D114 | 2026-12-20 | Games have a location: the admin keeps a list of places (Admin → Standorte/Locations: add, rename, delete; names unique whatever the case, 1 to 40 visible characters) and picks a game's place on the game page, where everyone sees it ("Standort: …"); a place deleted meanwhile is reported. Deleting a place only takes it off its games. The API lists, adds, renames and deletes places (`/api/v1/locations`), and a game's `location` is its place's name, set with the game's PATCH or POST (null or blank: none; an unknown name is refused, so a typo doesn't make a new place). Migration 0027 | The collection is spread over several shelves and boxes | Michael |
| D115 | 2026-12-20 | Levels have no "no thanks" any more: the slider runs from "don't care" (0) to 5; features keep their three buttons. Migration 0028 turns a saved level "no thanks" into 1 (very little), and /welcome and the guest page read an older link's -1 as 1 too. A level then only counts in the match, plus the existing rule that a game 4 or more above someone's level moves below the line. Supersedes the level part of D105/D106 | "Complexity: no thanks" ruled out almost every game, since nearly every game has some complexity; it read as "as little as possible" but acted as a veto | Michael |
| D116 | 2026-12-20 | Titles and descriptions lose invisible characters: runs of variation selectors (BGDB's texts had one after the first word of each paragraph), zero-width spaces, word joiners, byte order marks, tag characters and bidirectional controls. A single variation selector after an emoji or symbol stays (❤️, 1️⃣), and so does the zero-width joiner of emoji like families. Cleaned whenever a game is saved (form, API, BGDB import), in the import's form, and in BGG's description; migration 0029 cleans the collection with the same function, which the migration runner gives to SQLite | 85 of 97 descriptions carried hidden runs, invisible on the page but copied along with the text | Michael |
| D117 | 2026-12-20 | The game length preference is an upper limit, "Spiele bis etwa"/"Games up to about": a game up to that length gets the full 20%, a longer one the liked length divided by its typical length (60 minutes liked, 120 minutes game: half); the slider's end, 180+, sets no limit. Before, shorter games lost as much as longer ones, though short games are often played several rounds. Saved values keep their number and now mean the limit; the evening's maximum length still rules games out. | Short games get replayed; only "too long" is a personal taste, the evening's time is the lobby's limit | No migration: the stored minutes keep their meaning as the new limit |
| D118 | 2026-12-20 | Little waiting (fast) is one-sided: a game with more than the player's level counts fully, less costs as before, and more never moves a game below the line. Before, someone with fast at 1 pushed every game where everyone plays at once below the line for the whole group. | Nobody minds waiting less than they would accept | Other levels stay two-sided: too simple or too much talking can be as wrong as too much |
| D119 | 2026-12-20 | (Replaced by D129.) The feature part counts what a game has of a player's liked features, not what it lacks: the best gives 0.8, the second 0.1 more, the third another 0.1, divided by what the player's likes can reach (one like: 0.8, two: 0.9, three or more: 1), so a game with all of someone's likes (up to three) is full. Before it was the share of all liked features, so a game with only liked features lost points for the ones it didn't have, and liking more features lowered every game and the player's say in the group. | A like means "I enjoy this", not "I want all of these at once" | Only the best feature counting (no bonus for more); share of liked features (the old rule) |
| D120 | 2026-12-21 | BGG's weight stays a reference next to the complexity in the admin form and is not copied into it; complexity comes from BGDB on import and from the admin or the API after that | Copying would overwrite values already checked, and the weight is visible for comparison anyway; copying on linking was the alternative | Michael |
| D121 | 2026-12-21 | The project is released under the MIT License; bundled third-party files and fetched data keep their own terms (README, "License") | Short and permissive, like the libraries it uses. MPL 2.0's copyleft wouldn't cover hosting a changed copy, and AGPL-3.0 was not wanted | Michael |
| D122 | 2026-12-21 | The browser tests run axe-core (WCAG 2.2 A and AA) on every main page on all three screens, including the voting states on both phones, the suggestions, the guest page and /welcome; a serious or critical finding fails the test. Not covered: the first-run setup page and the results of a barcode or title lookup. axe-core is kept in the tests, never served; the tests check its SHA-256 before using it. First finding fixed: the language buttons' names ("Deutsch", "English") didn't contain their visible text (DE, EN), which speech control needs; the name now comes from the visible code plus hidden text | Issue #44; automated checks keep accessibility from slipping with each change | Default |
| D123 | 2026-12-21 | A logged-in player sees their own match on every game in the list (and tiles), on the game page and on its expansions there, worked out exactly as on the suggestions page; a refused feature or far too much of a level shows "No thanks" or "Too much" instead of a number, like the per-player matches there. They can sort the list by it ("Best match"): by the number shown, games marked "No thanks" or "Too much" last; player count, recent plays and BGG's best player count don't move a game there, since the list doesn't show them. A player who hasn't said anything yet (no likes, refusals, levels, length or ratings) sees no match, since every game would be 50 %. Lent games get a match too, since the list shows them | Asked for by Michael; the list answers "would I like this?" without opening the suggestions | Michael |
| D124 | 2026-12-21 | A profile has an optional date of birth, set on the Me page and the guest page (it travels in the welcome link as `b`), by the admin on the profile's page and through the API (`GET /api/v1/profiles`, `PATCH /api/v1/profiles/{name}`). When the suggestions or a lobby have no age typed in, the youngest player's age is the age limit; players without a date of birth don't count, and ages from 18 on set no limit (box ages stop below that). The age field shows that age as its placeholder and the lobby shows "age 8+ (youngest player)"; a typed age still wins. Others see only that age, never the date. A member joining while a vote runs can tighten the limit for the current and next rounds, as the player count already does. Dates from 1900 to today; a wrong one on the Me page is the only thing not saved, and one in a welcome link is dropped (and not shown). Schema 30 | Asked for by Michael: kids' profiles should only get games they're old enough for without typing their age each time | Michael |
| D125 | 2026-12-21 | The links to Home, My preferences, Lobbies, Games and Admin move from the footer into a menu behind a button at the top right, next to the language switch, on every page and screen size. It is a `<details>` element, so it opens without script; a small script closes it on Escape (focus back to the button), on a click elsewhere and when Tab leaves it. The page you are on is marked (`aria-current`). The footer keeps only the credits. | One place to move between the main pages that stays reachable at the top of long pages, instead of a footer below the lists. |
| D126 | 2026-12-21 | (Ausscheiden part replaced by D127) Four more features players like or refuse: Risiko / Push your luck (Push Your Luck, Russian roulette), Ausscheiden / Elimination (Player Elimination), Zeitdruck / Time pressure (Real-Time, Speed Matching) and Gruselig / Scary (Horror). Migration 0031 adds them to new and existing databases; a trait the admin already made under the same slug or name stays as it is and gets no tags from it (the guest page then asks about a feature the server doesn't have, and that answer is dropped). Player Elimination leaves direct conflict once another feature counts it, so being knocked out counts once; whoever refused direct conflict also refuses Ausscheiden, which keeps their ranking. Dexterity is now a steady hand only (quick reactions are time pressure). Checked against the other features and levels: risk is a choice to push on (luck is how much chance decides), time pressure is speed (little waiting is how long you wait for your turn), Gruselig is only horror (adult content is the age limit's job). | Each splits players clearly and is mostly useful as a "no thanks"; none means the same as, or contradicts, an existing feature or level. The English name avoids "Risk", the conquest game. |
| D127 | 2026-12-21 | Ausscheiden is dropped again: being knocked out is direct conflict. Migration 0032 removes the feature 0031 made (with its answers) and gives Player Elimination back to direct conflict, unless an elimination feature the admin made counts it. v0.23.0 never ran in production. | The two meant the same thing to the people who answer them; one question is enough. |
| D128 | 2026-12-21 | Four more features: Aufbau / Building (City Building main, Territory Building, Tableau Building, Network and Route Building, Tile Placement), Ermitteln & Schlussfolgern / Investigating & deduction (Deduction), Party & Humor (Party Game main, Humor) and Teams (Team-Based Game). Migration 0033 adds them like 0031 did; a trait the admin already made under the same slug or name stays as it is. Deck building stays with cards; BGG's "Family" isn't used, because it means easy to learn, which complexity already says. | Each splits players; checked against the other features and levels: building is not planning (how far ahead you think), investigating is not bluffing (deceiving others), teams are not cooperative (everyone against the game). "Kombinieren" was avoided: it also means combos. |
| D129 | 2026-12-22 | Liked features are a bonus: each one a game has adds 0.1 to the player's match, up to three, and the rest of the match is scaled to 0.7. A refused feature costs the group 0.2, twice a like, and still moves the game below the line (D50). With likes A and B and C refused: A+B best, then A, then a game without any of them; below the line A+B+C, A+C, C. | Under D119 liking dice lowered every card game (0.8/0.9 instead of full), and a game without any liked feature got 0 in a part that counted twice. The owner: lacking a liked feature shouldn't cost much; penalties are for what someone refuses. | A refused feature only as a cost, without the line (owner kept the line); refusals averaged over the group (one person's "no thanks" would vanish in a big group) |
| D130 | 2026-12-23 | A fourth answer for features: "Unbedingt" / Must have, after "Mag ich". It counts like a like when the game has the feature, and each must have the game lacks costs 0.1 of that player's match (not below 0). It only lowers that player's own match, so in a group it is averaged; unlike "no thanks" it never moves a game below the line. Guests (lobby, guest page, welcome link) have it too. Migration 0034 lets preferences hold 2. | With likes as a gentle bonus (D129), "I like it" couldn't also say "I really want this". The owner asked for a step between "I like this" and "without it, it's a minus"; OkCupid-style importance levels do the same. | A must have as a wall like "no thanks" (one person's wish would push most games below the line for everyone) |
| D131 | 2026-12-23 | The admin reads anyone's answers: Admin → Profiles → a profile shows, read only, what they must have, like and refuse, the levels they want and their length. `GET /api/v1/profiles/{name}` gives the same: every feature as `must`, `like`, `dont_care` or `no_thanks`, every level wanted (`null` for don't care) and `minutes` (`null` for any). Only the person changes them, on their Me page. | Asked for by Michael: to suggest which game to buy next from what the household likes, the admin and scripts need to see the preferences. | Letting the admin change them (the answers are each person's own); putting them in `GET /api/v1/profiles` (the list stays short) |
| D132 | 2026-12-25 | The host's "End the round" becomes "Count the votes now" / "Jetzt auswerten", with a hint that it counts the votes cast so far without waiting; while someone hasn't voted it asks first ("Only 1 of 3 have voted…"), and before the first vote the hint says why it is greyed out. "Close lobby" moves out of the folded settings to the end of the lobby page, and admins can close any lobby there too. | From the first real test: the owner wanted to end a vote although not everyone had voted, and to close lobbies so they don't linger; both existed but weren't found (a button only described as "ends by itself", a close button inside "Settings"), and admins couldn't close other people's lobbies. | Counting a round with no votes at all (there is nothing to count; the host can vote first); a close button per lobby in the lobby list (the list has no confirm step) |
| D133 | 2026-12-25 | On every page with sliders (preferences, guest page, game form), a slider that a scroll gesture moved is set back one frame later and only after a touch that started on it, and the page lines itself up with the screen again 0.3 s after a field that brings up the keyboard or a picker loses focus. | On an iPhone the menu button didn't react and nothing on the page did until Save was tapped. It doesn't happen in WebKit on Linux; the closest known causes are iOS Safari bugs after the keyboard or date picker closes (WebKit 297779, 300523) and a native slider still holding the touch while the script changed it. Both changes are harmless where those bugs don't occur. | Guessing at bigger changes (a sticky header, no `touch-action` on sliders) without knowing the cause |

## Open questions

None at the moment.

## Risks

| Risk | Effect | Response |
|---|---|---|
| BGG token is delayed or refused | No BGG covers or fallback data | Own photos, BGDB and manual entry still work |
| Barcode coverage has gaps; the Catan code in BGDB's own docs was not found | Some scans find nothing | Fall back to title search and save the match |
| BGDB's weekly limit | Low: the collection has about 50 games; the free token allows 250 game lookups a week | Store imported data, keep answers in memory (D74), show the lookups left |
| Estimated trait scores are wrong | Poor recommendations | Admin can correct them |
| Guest network set up incorrectly | Guests reach private services, also by routing through the server | Firewall by interface, block by default, and test from a guest phone before use, including a route through the server to the home address |
| The reverse proxy buffers the live updates, or several open tabs use up the browser's connections per host | Lobby pages stop updating | Still to check on the live site with two phones in one lobby (moved out of phase 5, which is done); HTTP/2 avoids the connection limit |
| The QR code holds the address the server sees; behind the reverse proxy it could say http or an internal host | Phones open a wrong address | Proxy headers are trusted from the reverse proxy's network (phase 5; the Secure cookie shows https arrives). Still to check: scan a lobby code from a phone on the live site |

## Progress log

Newest first.

### 2026-12-18

- Box photos can be cropped and turned (D77), by touch, mouse or keyboard. Tested in WebKit and
  Chromium on phone and desktop screens. Version 0.3.0.
- Barcodes can be scanned live from the camera (D78). Browser tests use a pretend camera that
  shows a barcode; they pass in Chromium and WebKit, and passed once in Firefox. Michael tried
  live scanning and photo cropping on his Android phone with 0.3.0: both work.
- BGG part built against made-up answers in BGG's format (D79, D80): linking a game, BGG's cover
  and details where ours are missing, credits, and one command that deletes all BGG data. It is
  switched off until the BGG token arrives; the first real answer will confirm the format.
  Version 0.4.0.
- BGG's best player count and language poll in suggestions (D81).
- 0.4.0 is deployed; the BGG part stays off until the token is set. Phase 5 done: data
  survived both container replacements today.
- API keys can be entered in the admin area, with the server's setting as fallback (D82).
- A JSON API for scripts (D83), and the levels communication and creativity (D84).
- Direct conflict and theme became features from tags (D85).
- 0.5.0 released. Levels a game wasn't rated for no longer count as 0 (D86), version 0.5.1.
- 0.5.1 is deployed: schema 20, all 26 games kept, the saved zeros became "not rated".
- The `rate-games` skill for Claude Code (D87), and copy and rotate buttons for the API key
  (D88). Version 0.6.0.
- The "Powered by BGG" logo replaces the text credit (D80); checked in light and dark mode on
  phone and desktop screens.
- Barcodes through GameUPC first, with BGG's covers for chosen matches (D89); where to get each
  key, and credits for all three services in the footer (D90). Version 0.7.0.
- GameUPC gives only the BGG id and name; covers come from BGG's API by linking the game, and
  a sure match searches BGDB by its name at once (D91). Version 0.7.1.
- BGG search and linking in the API, and in the rate-games skill (D92). Version 0.7.2.
- All games rated (levels from research, BGG weights) and linked to BGG; junk tags cleaned up, and
  BGDB's odd tag names are mapped on import (D93); levels in a fixed order on game pages (D94), and as small bars in the game list (D95).
  Version 0.8.0.
- Adding a game from a title search links it to BGG without a step, where the match is clear
  (D96). Version 0.8.1.
- The form shows that BGG cover before saving (D97); exact-name searches for pairing, quotes and
  paging on BGG's search page (D98); required fields marked (D99); the game count
  always shown (D100). Version 0.8.2.
- Feedback while searching or saving, and every reason a game isn't saved (D101). Version 0.8.3.
- Lending games to profiles; lent games aren't suggested (D102). Version 0.9.0.
- The game list sorts by title or any level, and shows a list or tiles (D103). Version 0.10.0.
- A page on GitHub Pages where guests fill in their preferences before a visit; the link it makes creates their profile at our place (D104). Version 0.11.0.
- 2026-12-19: Features in the profile are three buttons each, levels one slider each with "no thanks" at the far left; -1 means no thanks everywhere; "Spielbrett" is gone (D105). Version 0.12.0.
- 2026-12-19: Player levels are whole steps from -1 (no thanks) to 5; no -0.5 stop (D106). Version 0.13.0.
- 2026-12-20: Feature buttons in the same order as the level sliders: Nein danke, Mir egal, Mag ich (D107). The guest page says the browser keeps the answers and the link, so guests just open it again when they arrive. Version 0.13.1.
- 2026-12-20: Sort by one field and the order in another, applied right away; the lobby's game page sorts by levels; footer links to preferences and lobbies (D108). Version 0.14.0.
- 2026-12-20: Security hardening of the guest import (D109); the admin can keep a guest profile (D110); footer link home; photo test reads the saved file, not the <img>, which WebKit sometimes hadn't painted. Version 0.14.1.
- 2026-12-20: The API manages tags and features (D111), lends games, records plays and reads and replaces covers (D112); the admin's feature form keeps the main tag; unused tags are removed by themselves (D113). Version 0.15.0.
- 2026-12-20: Games have a location, kept in Admin → Locations and chosen on the game page or through the API (D114). Version 0.16.0.
- 2026-12-20: Levels lose "no thanks": the slider starts at "don't care", and a saved "no thanks" becomes 1 (D115). Version 0.17.0.
- 2026-12-20: Invisible characters leave titles and descriptions on every save and in the collection (D116). Version 0.18.0.
- 2026-12-20: The game length preference is an upper limit: shorter games no longer lose points (D117); more than the preferred little waiting never costs (D118); a game's liked features count without a cost for the ones it lacks (D119). Version 0.19.0.
- 2026-12-21: Phase 3 done: BGG's weight stays a reference (D120). MIT License added (D121), also in the image. GameUPC client checked against the test service while the production key is pending.
- 2026-12-21: Accessibility checks with axe-core in the browser tests (D122); the language buttons' names now contain DE and EN. Version 0.19.1.
- 2026-12-21: Logged in, the game list and game page show your own match, and the list sorts by it (D123). Version 0.20.0.
- 2026-12-21: Profiles have an optional date of birth; without a typed age, the youngest player's (under 18) limits suggestions and lobbies (D124). Version 0.21.0.
- 2026-12-21: A menu button at the top holds the page links from the footer (D125). Version 0.22.0.
- 2026-12-21: Features Risiko, Ausscheiden, Zeitdruck and Gruselig; Player Elimination leaves direct conflict (D126). Version 0.23.0.
- 2026-12-21: Ausscheiden dropped, Player Elimination is direct conflict again (D127). Version 0.23.1.
- 2026-12-21: Features Aufbau, Ermitteln & Schlussfolgern, Party & Humor and Teams (D128). Version 0.24.0.
- 2026-12-22: Liked features add the same bonus each; one a game lacks costs nothing; a refused feature costs twice a like (D129). Version 0.25.0.
- 2026-12-23: Features have a fourth answer, "Unbedingt" / Must have: a game without it costs that player 0.1 (D130). Version 0.26.0.
- 2026-12-23: The admin reads every profile's preferences, on the profile's page and through `GET /api/v1/profiles/{name}` (D131). Version 0.27.0.
- 2026-12-25: The host counts a round early with a question first, "Close lobby" is in sight, and admins close any lobby (D132). Version 0.28.0.
- 2026-12-25: Pages with sliders hardened against iPhone touch problems (D133). Version 0.28.1.
- 0.2.0 is deployed with the BGDB token (free plan: 1,500 requests and 250 game lookups a week).
  The first real scan worked on an Android phone: the second photo was read, BGDB knew the
  barcode, and the game was saved with its barcode and 12 tags. The first photo had no readable
  barcode. The database was upgraded on start and its file and backups were kept; it held no
  games yet, so an update with real games is still untested.
- Version 0.2.0 (BGDB import and barcode photos). The first try at the release stopped because
  the version in the project file still said 0.1.0; the release check caught it, nothing was
  published.
- Barcode photos: "Photograph the barcode" opens the phone's camera, the server reads the barcode
  and the lookup goes on as if it had been typed. Tested with generated, tilted and blurred photos
  up to 27 megapixels; a real box on real phones is still to be tested.
- BGDB import: title search, typed barcodes, the form filled in from BGDB, barcodes saved with the
  game, credits, limits and the lookups left this week. Tested against a fake BGDB; three real
  requests checked the format. The free token works (90 requests a minute, 1,500 a week, 250 game
  lookups a week).
- A phone on the guest Wi-Fi opens the app by name, with a valid certificate; other names and
  ports on the server don't answer from there.
- Guest phone test: the server is reachable from the guest Wi-Fi by address, but the name pointed
  guests to the home address, because the router passed lookups to the home DNS server. The router
  now asks public DNS servers (D68).
- Deployed to the homelab (`v0.1.0`). The guest proxy got its own certificate a minute after the
  first start; until then guests would have seen a certificate warning.
- Guest Wi-Fi set up: the server is on the guest network with its firewall, a separate guest reverse
  proxy is deployed (D67), and the public DNS record is in place. Released `v0.1.0`; the image is
  public on GHCR.
- History reset to a single commit before making the repository public (it described the homelab in
  detail).
- Guest Wi-Fi plan changed: Wi-Fi instead of a cable, a public DNS record (D64–D66). Q2 and Q3
  answered by D60 and D61.
- No unauthenticated access to BGG: the XML API answers 401 without a token (tested with one
  request).
- Merged the ranking (PR #4), suggestion polish and sample data (PR #5), and BGG-style tags with
  preferred levels (PR #6).
- Merged search and filters for the game list (PR #7); planned the game list inside a lobby (D52).
- Built editing of properties and tags in the admin area.
- Lobby, part 1: open, join by code or list, leave, change limits, close, expiry; suggestions follow
  the members live on every phone (D54, D55).
- Voting in rounds with a result on every phone (D56).
- Suggesting games from the whole collection inside a lobby, in addition to the automatic ones (D52,
  D57); loading games got much faster (an expansion lookup was quadratic).
- Joining by QR code, quick guests and guest cleanup (D58).
- History and ratings: plays from lobby results, stars, "My plays", and their effect on the ranking
  (D59–D61).

### 2026-12-17

- Merged the project setup (PR #1) and profiles (PR #2).
- Merged the admin area and manual game catalog (PR #3).
- Built profiles, PINs, preferences and the German/English interface.
- Added the rules from BGG's API terms.
- Agreed on scope and main decisions.
- Compared data sources and tested BGDB search, game details and barcode lookup.
- Created this file and the GitHub repo (private at first).
- Built the project setup: app skeleton, devcontainer, tests and workflows.
