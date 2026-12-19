#!/usr/bin/env python3
"""Talk to the Casa Ludica API with the key from an env file, without ever showing the key.

The env file holds two lines (other lines and comments are ignored):

    CASA_LUDICA_URL=https://games.example.org
    CASA_LUDICA_API_KEY=<the key from Admin -> API keys>

Usage:
    casa_ludica_api.py [--env FILE] check
    casa_ludica_api.py [--env FILE] games
    casa_ludica_api.py [--env FILE] get "/api/v1/bgdb/search?q=Catan Junior"
    casa_ludica_api.py [--env FILE] post /api/v1/games < game.json
    casa_ludica_api.py [--env FILE] patch /api/v1/games/7 < change.json
    casa_ludica_api.py [--env FILE] tags 7 --add "Take That" --remove "Dice Rolling"

The file is --env, else $CASA_LUDICA_ENV, else ~/.config/casa-ludica/api.env. Only the Python
standard library is used, so it runs anywhere Python 3.10+ does.
"""

import argparse
import contextlib
import http.client
import json
import os
import stat
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_ENV = Path("~/.config/casa-ludica/api.env")
PREFIX = "/api/v1/"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
TIMEOUT = 30


class Problem(Exception):
    """Something to tell the user; never contains the key."""


def env_path(given: str | None) -> Path:
    return Path(given or os.environ.get("CASA_LUDICA_ENV") or DEFAULT_ENV).expanduser()


def read_env(path: Path) -> dict[str, str]:
    """KEY=VALUE lines; "export " in front and quotes around the value are allowed."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise Problem(f"No env file at {path}") from None
    except OSError as error:
        raise Problem(f"Can't read {path}: {error.strerror}") from None
    values = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.removeprefix("export ").partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[name.strip()] = value
    return values


def settings(path: Path) -> tuple[str, str]:
    values = read_env(path)
    url = values.get("CASA_LUDICA_URL", "").rstrip("/")
    key = values.get("CASA_LUDICA_API_KEY", "")
    missing = [
        name
        for name, value in (("CASA_LUDICA_URL", url), ("CASA_LUDICA_API_KEY", key))
        if not value
    ]
    if missing:
        raise Problem(f"{path} has no {' and no '.join(missing)}")
    if "?" in url or "#" in url:
        raise Problem("CASA_LUDICA_URL must be the site's address only, without a path")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Problem("CASA_LUDICA_URL must look like https://games.example.org")
    if parts.scheme == "http" and parts.hostname not in LOCAL_HOSTS:
        raise Problem("CASA_LUDICA_URL must use https, so the key isn't sent in the clear")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise Problem("CASA_LUDICA_URL must be the site's address only, without a path")
    if any(char.isspace() for char in key) or not key.isprintable():
        raise Problem("CASA_LUDICA_API_KEY has spaces or characters a key never has")
    return url, key


def warn_if_others_can_read(path: Path) -> None:
    try:
        mode = path.stat().st_mode
    except OSError:
        return
    if mode & (stat.S_IRGRP | stat.S_IROTH):
        print(f"Note: others can read {path}; chmod 600 it", file=sys.stderr)


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    # A redirect could carry the key to another address
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: PLR0913
        raise Problem(f"The site answered with a redirect ({code}); check CASA_LUDICA_URL")


def _opener(url: str) -> urllib.request.OpenerDirector:
    handlers: list[urllib.request.BaseHandler] = [_NoRedirects()]
    if urllib.parse.urlsplit(url).hostname in LOCAL_HOSTS:
        # A proxy would see the key in the clear over plain http
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def api_path(path: str) -> str:
    """The path checked, with its query encoded, so "?q=Catan Junior" works as typed."""
    parts = urllib.parse.urlsplit(path)
    route = parts.path
    if (
        parts.scheme
        or parts.netloc
        or not route.startswith(PREFIX)
        or "//" in route
        or ".." in route
        or "\\" in route
        or not route.isprintable()
        or " " in route
    ):
        raise Problem(f"Path must start with {PREFIX} and name an API route")
    query = urllib.parse.urlencode(urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
    return route + (f"?{query}" if query else "")


def call(url: str, key: str, method: str, path: str, body: object = None) -> object:
    path = api_path(path)
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url + path, data=data, method=method)  # noqa: S310
    request.add_header("Authorization", f"Bearer {key}")
    request.add_header("Accept", "application/json")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with _opener(url).open(request, timeout=TIMEOUT) as answer:
            text = answer.read().decode()
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:2000]
        with contextlib.suppress(ValueError, AttributeError):
            detail = json.loads(detail).get("detail", detail)
        raise Problem(f"{method} {path} failed with {error.code}: {detail}") from None
    except urllib.error.URLError as error:
        raise Problem(f"Can't reach {url}: {error.reason}") from None
    except TimeoutError:
        raise Problem(f"{url} didn't answer within {TIMEOUT} seconds") from None
    except (http.client.HTTPException, OSError, UnicodeDecodeError) as error:
        raise Problem(f"{method} {path}: the answer broke off or was garbled ({error})") from None
    try:
        return json.loads(text) if text else None
    except ValueError:
        raise Problem(f"{method} {path}: the answer isn't JSON; check CASA_LUDICA_URL") from None


def summary(game: dict) -> dict:
    """A game without its long descriptions."""
    fields = ("id", "title", "min_players", "max_players", "min_minutes", "max_minutes")
    return {
        **{field: game[field] for field in fields},
        "levels": game["levels"],
        "tags": game["tags"],
        "bgg": game.get("bgg"),
        "page": game["page"],
    }


def read_body() -> object:
    try:
        return json.load(sys.stdin)
    except ValueError as error:
        raise Problem(f"Standard input isn't JSON: {error}") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--env", help=f"env file (default $CASA_LUDICA_ENV or {DEFAULT_ENV})")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="test the address and the key")
    commands.add_parser("games", help="the collection without descriptions")
    for name in ("get", "post", "patch", "delete"):
        command = commands.add_parser(name, help=f"{name.upper()} a path under {PREFIX}")
        command.add_argument("path")
    tags = commands.add_parser("tags", help="add or remove tags of a game, keeping the others")
    tags.add_argument("game_id", type=int)
    tags.add_argument("--add", action="append", default=[], metavar="TAG")
    tags.add_argument("--remove", action="append", default=[], metavar="TAG")
    args = parser.parse_args(argv)

    path = env_path(args.env)
    try:
        url, key = settings(path)
        warn_if_others_can_read(path)
        if args.command == "check":
            levels = call(url, key, "GET", PREFIX + "levels")
            print(f"OK: {url} accepts the key ({len(levels)} levels)")
            return 0
        if args.command == "tags":
            game_path = f"{PREFIX}games/{args.game_id}"
            current = call(url, key, "GET", game_path)["tags"]
            removed = {name.casefold() for name in args.remove}
            names = [name for name in current if name.casefold() not in removed]
            have = {name.casefold() for name in names}
            names += [name for name in args.add if name.casefold() not in have]
            result = call(url, key, "PATCH", game_path, {"tags": names})
        elif args.command == "games":
            result = [summary(game) for game in call(url, key, "GET", PREFIX + "games")]
        elif args.command in ("get", "delete"):
            result = call(url, key, args.command.upper(), args.path)
        else:
            result = call(url, key, args.command.upper(), args.path, read_body())
    except Problem as problem:
        print(f"Error: {problem}", file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
