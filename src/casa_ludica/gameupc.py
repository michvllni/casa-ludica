"""GameUPC (gameupc.com): which BoardGameGeek game a barcode belongs to (D89).

GameUPC is a community database. For a barcode nobody has confirmed yet it suggests games from
a search; once people have chosen the same game twice, the match counts as verified. Only its
production database is used, and only with an own key: its public test key reaches a database
that is wiped now and then and that anyone can write to, so the app never uses it. Without a key
the client is off and barcodes go to BGDB as before.

Suggestions carry BGG's ids and links to BGG's pictures; those pictures are BGG data (see
bgg_data.py and PROJECT.md, "BGG rules").
"""

import http.client
import json
import math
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

API = "https://api.gameupc.com/v1"
SITE = "https://gameupc.com"
USER_AGENT = "casa-ludica (+https://github.com/michvllni/casa-ludica)"
TIMEOUT = 10
SPACING = 1.0  # seconds between two requests; GameUPC runs on a small budget
MAX_ANSWER = 1024 * 1024
KEEP_SECONDS = 30 * 60  # an answer is kept this long, so choosing a game asks no second time
MAX_KEPT = 200
MAX_SUGGESTIONS = 8
PICTURE_HOSTS = ("cf.geekdo-images.com",)
BARCODE = re.compile(r"[0-9]{8,14}")


class GameUpcError(Exception):
    """GameUPC could not answer. kind is "limit", "refused" (the key) or "unavailable"."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


@dataclass(frozen=True)
class Suggestion:
    bgg_id: int
    name: str
    year: int | None
    thumbnail: str | None  # links to BGG's picture server, or None
    image: str | None
    confidence: int | None  # 0 to 100, for matches not verified yet


@dataclass(frozen=True)
class Lookup:
    ean: str
    verified: bool  # people confirmed the first suggestion
    suggestions: tuple[Suggestion, ...]

    def find(self, bgg_id: int) -> Suggestion | None:
        return next((s for s in self.suggestions if s.bgg_id == bgg_id), None)


def configured_token() -> str | None:
    """From a mounted secret file, or from the environment."""
    if file := os.environ.get("CASA_LUDICA_GAMEUPC_TOKEN_FILE"):
        token = Path(file).read_text(encoding="utf-8").strip()
        if not token:
            raise ValueError(f"The GameUPC token file {file} is empty")
        return token
    return os.environ.get("CASA_LUDICA_GAMEUPC_TOKEN") or None


Opener = Callable[[urllib.request.Request, float], Any]


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Following a redirect could carry the key to another host."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirects)


def _open(request: urllib.request.Request, timeout: float) -> Any:
    return _OPENER.open(request, timeout=timeout)


def _picture(value: Any) -> str | None:
    if not isinstance(value, str) or len(value) > 1000:
        return None
    parts = urllib.parse.urlsplit(value)
    return value if parts.scheme == "https" and parts.hostname in PICTURE_HOSTS else None


def _suggestion(item: Any) -> Suggestion | None:
    if not isinstance(item, dict):
        return None
    bgg_id, name = item.get("id"), item.get("name")
    if not isinstance(bgg_id, int) or isinstance(bgg_id, bool) or not 0 < bgg_id < 10**9:
        return None
    if not isinstance(name, str) or not name.strip():
        return None
    name = " ".join(name.split())[:200]
    if not name.isprintable():
        return None
    year = item.get("published")
    year = (
        int(year) if isinstance(year, str | int) and re.fullmatch(r"\d{1,4}", str(year)) else None
    )
    confidence = item.get("confidence")
    if not isinstance(confidence, int | float) or isinstance(confidence, bool):
        confidence = None
    elif math.isfinite(confidence):  # JSON allows Infinity and NaN
        confidence = max(0, min(100, round(confidence)))
    else:
        confidence = None
    return Suggestion(
        bgg_id=bgg_id,
        name=name,
        year=year or None,
        thumbnail=_picture(item.get("thumbnail_url")),
        image=_picture(item.get("image_url")),
        confidence=confidence,
    )


def read_lookup(ean: str, answer: Any) -> Lookup:
    if not isinstance(answer, dict):
        raise GameUpcError("unavailable")
    items = answer.get("bgg_info")
    found: list[Suggestion] = []
    for item in items if isinstance(items, list) else []:
        suggestion = _suggestion(item)
        if suggestion and not any(s.bgg_id == suggestion.bgg_id for s in found):
            found.append(suggestion)
        if len(found) == MAX_SUGGESTIONS:
            break
    verified = answer.get("bgg_info_status") == "verified" and bool(found)
    return Lookup(ean, verified, tuple(found[:1] if verified else found))


class Client:
    """Without a key the client is off: barcodes go to BGDB alone."""

    def __init__(
        self,
        base: str = API,
        token: str | None = None,
        opener: Opener = _open,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.base = base.rstrip("/")
        self.token = token
        self.opener = opener
        self.clock = clock
        self.sleep = sleep
        self._turn = threading.Lock()  # one request at a time
        self._lock = threading.Lock()  # guards the fields below
        self._last = float("-inf")
        self._kept: dict[str, tuple[float, Lookup]] = {}

    @property
    def enabled(self) -> bool:
        return bool(self.token)

    def use_token(self, token: str | None) -> None:
        with self._lock:
            self.token = token
            self._kept = {}

    def kept(self, ean: str) -> Lookup | None:
        """A recent answer, without asking GameUPC."""
        with self._lock:
            kept = self._kept.get(ean)
        return kept[1] if kept and kept[0] > self.clock() else None

    def lookup(self, ean: str) -> Lookup:
        if not BARCODE.fullmatch(ean):
            raise GameUpcError("unavailable")
        if found := self.kept(ean):
            return found
        answer = self._request("GET", f"/upc/{ean}?search_mode=quality")
        found = read_lookup(ean, answer)
        now = self.clock()
        with self._lock:
            self._kept = {k: v for k, v in self._kept.items() if v[0] > now}
            if len(self._kept) < MAX_KEPT:
                self._kept[ean] = (now + KEEP_SECONDS, found)
        return found

    def vote(self, ean: str, bgg_id: int, user_id: str) -> None:
        """Tells GameUPC which game the barcode belongs to; two matching votes verify it."""
        if not BARCODE.fullmatch(ean) or not 0 < bgg_id < 10**9:
            raise GameUpcError("unavailable")
        self._request("POST", f"/upc/{ean}/bgg_id/{bgg_id}", {"user_id": user_id})
        with self._lock:
            self._kept.pop(ean, None)  # the next lookup shows what the vote changed

    def _request(self, method: str, path: str, body: Any = None) -> Any:
        if not self.token:
            raise GameUpcError("unavailable")
        with self._turn:
            with self._lock:
                wait = self._last + SPACING - self.clock()
            if wait > 0:
                self.sleep(wait)
            headers = {
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
                "x-api-key": self.token,
            }
            data = None
            if body is not None:
                data = json.dumps(body).encode()
                headers["Content-Type"] = "application/json"
            request = urllib.request.Request(  # noqa: S310
                self.base + path, data=data, headers=headers, method=method
            )
            try:
                with self.opener(request, TIMEOUT) as response:
                    text = response.read(MAX_ANSWER + 1)
            except urllib.error.HTTPError as error:
                kind = {429: "limit", 401: "refused", 403: "refused"}.get(error.code)
                raise GameUpcError(kind or "unavailable") from error
            except (OSError, ValueError, http.client.HTTPException) as error:
                raise GameUpcError("unavailable") from error
            finally:
                with self._lock:
                    self._last = self.clock()
        if len(text) > MAX_ANSWER:
            raise GameUpcError("unavailable")
        try:
            return json.loads(text) if text else None
        except ValueError as error:
            raise GameUpcError("unavailable") from error
