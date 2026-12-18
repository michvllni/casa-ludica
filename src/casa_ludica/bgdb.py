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


def _open(request: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - fixed https base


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

    def search(self, query: str, language: str) -> list[Hit]:
        params = {"q": query, "lang": language, "limit": "20"}
        answer = self._get("/search?" + urllib.parse.urlencode(params), SEARCH_SECONDS)
        return [_hit(game) for game in answer.get("data", []) if isinstance(game, dict)]

    def game(self, game_id: str, language: str) -> dict[str, Any]:
        if not GAME_ID.fullmatch(game_id):
            raise BgdbError("not_found")
        path = f"/games/{game_id}?" + urllib.parse.urlencode({"lang": language})
        return self._get(path, GAME_SECONDS)["data"]

    def barcode(self, ean: str) -> list[Hit]:
        """Games printed with this barcode; empty when BGDB doesn't know it yet."""
        try:
            answer = self._get("/editions?" + urllib.parse.urlencode({"ean": ean}), GAME_SECONDS)
        except BgdbError as error:
            if error.kind == "not_found":
                return []
            raise
        hits = [_hit(row["game"]) for row in answer.get("data", []) if isinstance(row, dict)]
        return list({hit.id: hit for hit in hits}.values())

    def _get(self, path: str, keep_seconds: float) -> Any:
        now = self.clock()
        with self._lock:
            kept = self._cache.get(path)
            if kept and kept[0] > now:
                return kept[1]
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(self.base + path, headers=headers)  # noqa: S310
        try:
            with self.opener(request, TIMEOUT) as response:
                self._note_limits(response.headers)
                body = response.read(MAX_ANSWER + 1)
        except urllib.error.HTTPError as error:
            self._note_limits(error.headers)
            if error.code == 429:
                raise BgdbError("limit", _seconds(error.headers.get("retry-after"))) from error
            if error.code in (404, 410):
                raise BgdbError("not_found") from error
            raise BgdbError("unavailable") from error
        except (OSError, ValueError) as error:  # no network, timeout, bad address
            raise BgdbError("unavailable") from error
        if len(body) > MAX_ANSWER:
            raise BgdbError("unavailable")
        try:
            answer = json.loads(body)
        except ValueError as error:
            raise BgdbError("unavailable") from error
        if not isinstance(answer, dict):
            raise BgdbError("unavailable")
        with self._lock:
            self._cache = {k: v for k, v in self._cache.items() if v[0] > now}
            self._cache[path] = (now + keep_seconds, answer)
        return answer

    def _note_limits(self, headers: Any) -> None:
        if headers is None:
            return
        left = _seconds(headers.get("x-ratelimit-weekly-detail-remaining"))
        limit = _seconds(headers.get("x-ratelimit-weekly-detail-limit"))
        if left is not None and limit:
            self.lookups_left, self.lookups_limit = left, limit


def _seconds(value: str | None) -> int | None:
    return int(value) if value and value.isdecimal() and len(value) < 10 else None


def _number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _hit(game: dict[str, Any]) -> Hit:
    players = game.get("players") or {}
    return Hit(
        id=str(game.get("id", "")),
        slug=str(game.get("slug", "")),
        name=str(game.get("name", "")),
        original_name=game.get("originalName") or None,
        year=_number(game.get("yearPublished")),
        min_players=_number(players.get("min")),
        max_players=_number(players.get("max")),
        expansion=game.get("kind") == "expansion",
    )
