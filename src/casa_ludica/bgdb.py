"""The Board Game Database (BGDB): search, game details and barcodes.

Reading needs no key; a free token raises the limits. Data and texts are CC BY-NC 4.0 and must be
credited with a link. Covers may not be shown on the free plans, so they are never used here.
Answers are kept in memory for a while, so reopening a form doesn't spend another lookup.
"""

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

API = "https://api.theboardgamedb.com/v1"
SITE = "https://theboardgamedb.com"
USER_AGENT = "casa-ludica (+https://github.com/michvllni/casa-ludica)"
TIMEOUT = 10
MAX_ANSWER = 2 * 1024 * 1024
SEARCH_SECONDS = 5 * 60  # BGDB: keep search results for a few minutes
GAME_SECONDS = 24 * 3600  # BGDB: read a game you show again after a day
GAME_ID = re.compile(r"[A-Za-z0-9-]{1,100}")
MAX_KEPT = 500  # answers kept in memory at most


class BgdbError(Exception):
    """BGDB could not answer. kind is "limit", "unavailable" or "not_found"."""

    def __init__(self, kind: str, wait_seconds: int | None = None) -> None:
        super().__init__(kind)
        self.kind = kind
        self.wait_seconds = wait_seconds


@dataclass(frozen=True)
class Hit:
    """A game in search results."""

    id: str
    slug: str
    name: str
    original_name: str | None
    year: int | None
    min_players: int | None
    max_players: int | None
    expansion: bool


def valid_ean(typed: str) -> str | None:
    """The barcode as 13 digits if it is an EAN-13 or UPC-A with a correct check digit."""
    digits = re.sub(r"[\s-]", "", typed)
    if not re.fullmatch(r"[0-9]{12,13}", digits):
        return None
    digits = digits.zfill(13)  # a UPC-A is an EAN-13 with a leading 0
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(digits[:12]))
    return digits if (10 - total % 10) % 10 == int(digits[12]) else None


def game_page(slug: str) -> str:
    return f"{SITE}/games/{urllib.parse.quote(slug, safe='')}"


def configured_token() -> str | None:
    """From a mounted secret file, or from the environment."""
    if file := os.environ.get("CASA_LUDICA_BGDB_TOKEN_FILE"):
        token = Path(file).read_text(encoding="utf-8").strip()
        if not token:
            raise ValueError(f"The BGDB token file {file} is empty")
        return token
    return os.environ.get("CASA_LUDICA_BGDB_TOKEN") or None


Opener = Callable[[urllib.request.Request, float], Any]


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """BGDB answers directly; following a redirect could carry the token to another host."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirects)


def _open(request: urllib.request.Request, timeout: float) -> Any:
    return _OPENER.open(request, timeout=timeout)


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _no_constants(name: str) -> None:
    raise ValueError(f"{name} is not a number")


class Client:
    def __init__(
        self,
        base: str = API,
        token: str | None = None,
        opener: Opener = _open,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.base = base.rstrip("/")
        self.token = token
        self.opener = opener
        self.clock = clock
        self._cache: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()
        # Game lookups left this week, from the last answer that said so
        self.lookups_left: int | None = None
        self.lookups_limit: int | None = None
        # After a refusal over a limit, nothing is asked until then
        self._blocked_until = 0.0
        # Counts key changes, so answers to the old key don't touch the new key's limits
        self._generation = 0

    def use_token(self, token: str | None) -> None:
        """Another token brings other limits, so what was learnt about the old ones is dropped."""
        with self._lock:
            self.token = token
            self.lookups_left = self.lookups_limit = None
            self._blocked_until = 0.0
            self._generation += 1

    def search(self, query: str, language: str) -> list[Hit]:
        params = {"q": query, "lang": language, "limit": "20"}
        answer = self._get("/search?" + urllib.parse.urlencode(params), SEARCH_SECONDS)
        data = answer.get("data")
        games = data if isinstance(data, list) else []
        return _usable([_hit(game) for game in games if isinstance(game, dict)])

    def game(self, game_id: str, language: str) -> dict[str, Any]:
        if not GAME_ID.fullmatch(game_id):
            raise BgdbError("not_found")
        path = f"/games/{game_id}?" + urllib.parse.urlencode({"lang": language})
        game = self._get(path, GAME_SECONDS).get("data")
        if not isinstance(game, dict):
            raise BgdbError("unavailable")
        return game

    def barcode(self, ean: str) -> list[Hit]:
        """Games printed with this barcode; empty when BGDB doesn't know it yet."""
        path = "/editions?" + urllib.parse.urlencode({"ean": ean})
        try:
            answer = self._get(path, GAME_SECONDS)
        except BgdbError as error:
            if error.kind != "not_found":
                raise
            # Unknown barcodes are kept too, so scanning the box again costs no lookup
            answer = {"data": []}
            self._keep(path, answer, self.clock() + SEARCH_SECONDS)
        rows = answer.get("data") if isinstance(answer.get("data"), list) else []
        hits = [_hit(_dict(row).get("game")) for row in rows if _dict(_dict(row).get("game"))]
        return list({hit.id: hit for hit in _usable(hits)}.values())

    def _get(self, path: str, keep_seconds: float) -> Any:
        now = self.clock()
        with self._lock:
            kept = self._cache.get(path)
            if kept and kept[0] > now:
                return kept[1]
            if now < self._blocked_until:
                raise BgdbError("limit", int(self._blocked_until - now) + 1)
            token, generation = self.token, self._generation
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(self.base + path, headers=headers)  # noqa: S310
        try:
            with self.opener(request, TIMEOUT) as response:
                self._note_limits(response.headers, generation)
                body = response.read(MAX_ANSWER + 1)
        except urllib.error.HTTPError as error:
            self._note_limits(error.headers, generation)
            if error.code == 429:
                wait = _seconds(error.headers.get("retry-after") if error.headers else None)
                with self._lock:
                    if generation == self._generation:
                        self._blocked_until = now + (wait if wait is not None else 60)
                raise BgdbError("limit", wait) from error
            if error.code in (404, 410):
                raise BgdbError("not_found") from error
            raise BgdbError("unavailable") from error
        except (OSError, ValueError) as error:  # no network, timeout, bad address
            raise BgdbError("unavailable") from error
        if len(body) > MAX_ANSWER:
            raise BgdbError("unavailable")
        try:
            answer = json.loads(body, parse_constant=_no_constants)
        except (ValueError, RecursionError) as error:
            raise BgdbError("unavailable") from error
        if not isinstance(answer, dict):
            raise BgdbError("unavailable")
        self._keep(path, answer, now + keep_seconds)
        return answer

    def _keep(self, path: str, answer: Any, until: float) -> None:
        now = self.clock()
        with self._lock:
            kept = {k: v for k, v in self._cache.items() if v[0] > now}
            if len(kept) >= MAX_KEPT:  # drop the answers that would expire first
                kept = dict(sorted(kept.items(), key=lambda item: item[1][0])[-(MAX_KEPT - 1) :])
            kept[path] = (until, answer)
            self._cache = kept

    def _note_limits(self, headers: Any, generation: int) -> None:
        if headers is None:
            return
        left = _seconds(headers.get("x-ratelimit-weekly-detail-remaining"))
        limit = _seconds(headers.get("x-ratelimit-weekly-detail-limit"))
        with self._lock:
            if left is not None and limit and generation == self._generation:
                self.lookups_left, self.lookups_limit = left, limit


def _seconds(value: str | None) -> int | None:
    return int(value) if value and value.isdecimal() and len(value) < 10 else None


def _number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _usable(hits: list[Hit]) -> list[Hit]:
    """Only games that can be shown and imported."""
    return [hit for hit in hits if GAME_ID.fullmatch(hit.id) and hit.name.strip()]


def hit_of(game: dict[str, Any]) -> Hit:
    """A game from BGDB, as its search would list it."""
    return _hit(game)


def _hit(game: dict[str, Any]) -> Hit:
    players = _dict(game.get("players"))
    return Hit(
        id=str(game.get("id", "")),
        slug=str(game.get("slug", "")),
        name=str(game.get("name", "")),
        original_name=str(game.get("originalName") or "") or None,
        year=_number(game.get("yearPublished")),
        min_players=_number(players.get("min")),
        max_players=_number(players.get("max")),
        expansion=game.get("kind") == "expansion",
    )
