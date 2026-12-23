# Casa Ludica

Board game recommendations for game night. Everyone has a taste profile, someone opens a lobby, and the group
votes on a shortlist of the games in the house.

Status, plan and decisions are in [PROJECT.md](PROJECT.md).

## Development

Open the folder in its devcontainer (VS Code: "Reopen in Container"). With Podman, set
`dev.containers.dockerPath` to `podman`.

| Command | What it does |
|---|---|
| `scripts/serve` | Development server on http://localhost:8000 |
| `scripts/check` | Linting, unit tests and Playwright browser tests, same as CI |
| `scripts/check tests/e2e` | Same, but only the browser tests |

Without VS Code, from the host:

```bash
npx @devcontainers/cli up --docker-path podman --workspace-folder .
npx @devcontainers/cli exec --docker-path podman --workspace-folder . scripts/check
```

With Podman 6.2, the first `up` can hang after "Container started". Cancel it and run it again; it then attaches to
the running container and finishes the setup.

Database changes are numbered SQL files in `src/casa_ludica/migrations/`, applied when the app starts. Never edit
one that has been released, and don't use `BEGIN`, `COMMIT` or `ROLLBACK` in them: each file already runs in its own
transaction.


To fill a local database with sample players and games: `uv run python -m casa_ludica.demo`
(in a container: `podman exec <name> python -m casa_ludica.demo`). It skips names that already exist.
## Release

Set the version in `pyproject.toml`, run `uv lock`, merge, then push a matching tag (`v0.2.0`). The workflow
publishes `ghcr.io/michvllni/casa-ludica:0.2.0`.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `CASA_LUDICA_ADMIN_PASSWORD_FILE` | - | File with the admin password, for example a mounted Vault secret. Wins over the next one |
| `CASA_LUDICA_ADMIN_PASSWORD` | - | Admin password |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Address of the reverse proxy. Needed behind HTTPS, otherwise cookies are not marked secure |
| `CASA_LUDICA_DATA` | `data` (`/data` in the image) | Folder for the SQLite database and uploads |
| `CASA_LUDICA_BGDB_TOKEN_FILE` | - | File with a free token from theboardgamedb.com, for higher limits. Wins over the next one |
| `CASA_LUDICA_BGDB_TOKEN` | - | The same token as a variable. Without one, BGDB allows 50 game lookups a week |
| `CASA_LUDICA_BGDB_URL` | BGDB's API | Only for tests, which point it at a fake BGDB |
| `CASA_LUDICA_BGG_TOKEN_FILE` | - | File with a BoardGameGeek API token. Wins over the next one |
| `CASA_LUDICA_BGG_TOKEN` | - | The same token as a variable. Without one, the app shows nothing from BGG |
| `CASA_LUDICA_BGG_URL` | BGG's XML API | Only for tests, which point it at a fake BGG |
| `CASA_LUDICA_GAMEUPC_TOKEN_FILE` | - | File with a GameUPC production key (ask GameUPC by email). With one, barcodes go to GameUPC first, then BGDB. Wins over the next one |
| `CASA_LUDICA_GAMEUPC_TOKEN` | - | The same key as a variable. GameUPC's public test key is never used |
| `CASA_LUDICA_GAMEUPC_URL` | GameUPC's production API | Only for tests, which point it at a fake GameUPC |

### API keys

The GameUPC, BGDB and BGG keys can also be entered in the admin area under "API keys", which also says where to get each one. A key saved there
works at once, without a restart, and wins over the variables above; removing it brings the
variable's key back. Saved keys are stored in the database (and so in its backups) and are never
shown again.

### API for scripts

Under "API keys", the admin can create one key for scripts (shown once, only its hash is kept).
Buttons copy the key, or the address and key as lines for an env file. "Rotate the key" makes a
new one after asking; the old one stops working at once. With the key, `/api/v1` reads and feeds
the catalog:

| Request | What it does |
|---|---|
| `GET /api/v1/levels` | The levels a game can have (slug, names, meaning) |
| `GET /api/v1/features` | What players like or refuse (conflict, theme, dice ...) and the tags that give a game each one |
| `GET /api/v1/tags` | Every tag, spelled as on BGG, with how many games have it |
| `GET /api/v1/games`, `GET /api/v1/games/{id}` | Games with their levels and tags |
| `GET /api/v1/bgdb/search?q=…` | Games on BGDB, and which are in the collection already |
| `GET /api/v1/bgg/search?q=…` | Games on BGG, and which game in the collection is linked to each (needs a BGG key, otherwise 503) |
| `POST /api/v1/games/{id}/bgg` | Link a game to a BGG game, `{"bgg_id": 123}`, like the game form: BGG's data and cover are stored apart from our fields; again to refresh |
| `DELETE /api/v1/games/{id}/bgg` | Undo a game's BGG link and remove its BGG covers |
| `POST /api/v1/games` | Adds a game: from `bgdb_id`, or from title, players and minutes. Fields given win over BGDB's |
| `PATCH /api/v1/games/{id}` | Changes only the fields given. `levels` merges (`null` removes one); `tags` replaces |
| `GET /api/v1/profiles`, `PATCH /api/v1/profiles/{name}` | Profiles with date of birth and age; `{"birth_date": "2015-12-18"}` sets it, `null` removes it |
| `GET /api/v1/profiles/{name}` | One profile with its preferences: each feature `must`, `like`, `dont_care` or `no_thanks`, each level wanted (`null`: don't care) and `minutes` (`null`: any length). Read only; an unknown name gives 404 |

Levels are 0 to 5 in steps of 0.5. Wrong values are refused with 422 and change nothing. Leaving
out `tags` (or sending `null`) keeps a game's tags; `[]` removes them all. Tag names are matched
regardless of upper or lower case. Requests may be up to 64 KB.

```sh
curl -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -X PATCH https://ludica.example/api/v1/games/12 \
  -d '{"levels": {"luck": 3, "planning": 3.5, "communication": 1}}'
```

Twenty wrong keys within five minutes from one address get 429 for a while.

### Rating games with Claude Code

The project skill `rate-games` (in `.claude/skills/`) lets Claude Code research games you name,
propose their levels and tags with the source of each value, and send them once you agree. It
reads the address and key from an env file, by default `~/.config/casa-ludica/api.env`:

```sh
CASA_LUDICA_URL=https://ludica.example
CASA_LUDICA_API_KEY=<the key>
```

"Copy as env file" on the API keys page copies both lines. If it says `http://` for a site
that is reached over https, the reverse proxy's headers aren't trusted (`FORWARDED_ALLOW_IPS`);
fix that or correct the line by hand. Keep the file readable only by you (`chmod 600`). The skill's helper,
`.claude/skills/rate-games/scripts/casa_ludica_api.py`, needs only Python 3.10 or newer, never
prints the key, refuses plain http to other machines and doesn't follow redirects.

### Admin password

With one of the two variables above, that password always applies. Without them, open `/admin` after the first start and
choose a password. You need the setup code from the container's log, so nobody else can do it first. The code changes
with every start until a password is set.

Forgotten the password you chose? Set `CASA_LUDICA_ADMIN_PASSWORD` and restart.

## Backups

Once a day the app writes a copy of its database to `backups/` in the data folder
(`casa-ludica-YYYY-MM-DD.db`) and keeps the newest 14. Cover photos in `covers/` are plain files:
back up the whole data folder to keep them too.

### BGG data

Data from BoardGameGeek is kept apart from the app's own: BGG's answer per linked game in the
`bgg_games` table, its covers in `covers/bgg/`, and BGG's ids on tags. If BGG ends the license, one
command deletes all of it, also from the database backups in `backups/`, and leaves everything else
as it is:

```sh
docker exec casa-ludica python -m casa_ludica.bgg_data delete-all
```

It also removes a BGG key saved in the admin area. Then remove the BGG token from the server
configuration and restart the app, so nothing is fetched again. Copies of the data
folder made outside the app (for example by a server backup) still hold BGG data until they expire.

To restore: stop the container, copy a backup over `casa-ludica.db`, delete `casa-ludica.db-wal`
and `casa-ludica.db-shm` if they exist, and start the container again.

## License

Casa Ludica is released under the [MIT License](LICENSE). These bundled files keep their own terms:

- `src/casa_ludica/static/powered-by-bgg.png`: BoardGameGeek's "Powered by BGG" logo, used as BGG's terms ask for
  when its data is shown. It belongs to BoardGameGeek and is not covered by the MIT License.
- `src/casa_ludica/static/vendor/zxing/`: the barcode reader zxing-wasm (MIT), with zxing-cpp
  (Apache 2.0) and libzueci (BSD 3-Clause, with a small MIT-licensed part) inside; their license
  texts are next to the files.
- `tests/e2e/vendor/axe-core/`: axe-core (MPL 2.0), only used by the browser tests.
- Data the app fetches and stores stays under its source's terms: BoardGameGeek's (see
  PROJECT.md, "BGG rules"), BGDB's (CC BY-NC 4.0, credited in the footer) and GameUPC's.
