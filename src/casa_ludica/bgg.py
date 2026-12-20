"""BoardGameGeek (BGG): search, game details and covers, through BGG's XML API 2.

BGG needs a registered token. Its terms (see PROJECT.md, "BGG rules") say: non-commercial use
only, no changes to its data, credit BGG, don't disturb its servers. So requests come only from the
server, one at a time and spaced out, and a game's answer is stored as received (see bgg_data.py).
"""

import html
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import Element

from defusedxml import ElementTree

from casa_ludica.hidden_text import strip_hidden

API = "https://boardgamegeek.com/xmlapi2"
SITE = "https://boardgamegeek.com"
# Covers come from BGG's picture server; nothing else is fetched from outside the API
IMAGE_HOSTS = ("cf.geekdo-images.com",)
USER_AGENT = "casa-ludica (+https://github.com/michvllni/casa-ludica)"
TIMEOUT = 15
SPACING = 5.0  # seconds between two requests to the API
MAX_HITS = 500  # search results kept; a search with this many may have cut some off
MAX_ANSWER = 5 * 1024 * 1024
MAX_IMAGE = 10 * 1024 * 1024
SEARCH_SECONDS = 10 * 60
MAX_KEPT = 200
IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
GAME_TYPES = ("boardgame", "boardgameexpansion")


class BggError(Exception):
    """BGG could not answer. kind is "limit", "busy", "unavailable" or "not_found"."""

    def __init__(self, kind: str, wait_seconds: int | None = None) -> None:
        super().__init__(kind)
        self.kind = kind
        self.wait_seconds = wait_seconds


@dataclass(frozen=True)
class Hit:
    """A game in BGG's search results."""

    id: int
    name: str
    year: int | None
    expansion: bool
    names: tuple[str, ...] = ()  # every name BGG listed it under, primary and alternate


@dataclass(frozen=True)
class Tag:
    id: int
    name: str
    kind: str  # "mechanic" or "category"


@dataclass(frozen=True)
class Game:
    """What the app reads from a stored BGG answer. Texts stay as BGG sent them."""

    id: int
    name: str
    year: int | None
    expansion: bool
    description: str
    image: str | None
    thumbnail: str | None
    min_players: int | None
    max_players: int | None
    min_minutes: int | None
    max_minutes: int | None
    min_age: int | None
    weight: float | None  # BGG's average complexity rating, 1 to 5
    weight_votes: int
    # Player counts the community voted best for, from the suggested players poll
    best_players: tuple[int, ...]
    best_players_votes: int
    # 1 (no text in the game) to 5 (unplayable in another language), the poll's most voted level
    language_level: int | None
    language_votes: int
    tags: tuple[Tag, ...] = field(default=())
    # BGG ids of the games this one expands
    expands: tuple[int, ...] = field(default=())


def game_page(bgg_id: int) -> str:
    return f"{SITE}/boardgame/{int(bgg_id)}"


def configured_token() -> str | None:
    """From a mounted secret file, or from the environment."""
    if file := os.environ.get("CASA_LUDICA_BGG_TOKEN_FILE"):
        token = Path(file).read_text(encoding="utf-8").strip()
        if not token:
            raise ValueError(f"The BGG token file {file} is empty")
        return token
    return os.environ.get("CASA_LUDICA_BGG_TOKEN") or None


Opener = Callable[[urllib.request.Request, float], Any]


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Following a redirect could carry the token to another host."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirects)


def _open(request: urllib.request.Request, timeout: float) -> Any:
    return _OPENER.open(request, timeout=timeout)


class Client:
    """Without a token the client is switched off, and the app shows nothing of BGG."""

    def __init__(
        self,
        base: str = API,
        token: str | None = None,
        opener: Opener = _open,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        image_hosts: tuple[str, ...] = IMAGE_HOSTS,
    ) -> None:
        self.base = base.rstrip("/")
        self.token = token
        self.opener = opener
        self.clock = clock
        self.sleep = sleep
        self.image_hosts = image_hosts
        self._turn = threading.Lock()  # one request at a time
        self._lock = threading.Lock()  # guards the fields below
        self._last = float("-inf")
        self._blocked_until = 0.0
        self._cache: dict[str, tuple[float, list[Hit]]] = {}

    @property
    def enabled(self) -> bool:
        return bool(self.token)

    def use_token(self, token: str | None) -> None:
        with self._lock:
            self.token = token
            self._blocked_until = 0.0

    def search(self, query: str) -> list[Hit]:
        """BGG's games by title. A title in quotes ("Wave") finds that exact name only."""
        query = " ".join(query.split())[:100]
        # Typed quotes vary by keyboard: "Wave", „Wave“, “Wave”, «Wave», »Wave«
        exact = len(query) >= 2 and query[0] in '"„“”«»' and query[-1] in '"“”»«'
        if exact:
            query = query[1:-1].strip()
        if not query:
            return []
        key = f'"{query.casefold()}"' if exact else query.casefold()
        now = self.clock()
        with self._lock:
            kept = self._cache.get(key)
            if kept and kept[0] > now:
                return kept[1]
        params = {"query": query, "type": ",".join(GAME_TYPES)}
        if exact:
            params["exact"] = "1"
        root = _xml(self._get("/search?" + urllib.parse.urlencode(params)))
        # BGG may list a game twice, for example an expansion also as a board game, and with an
        # alternate name first; the entries are merged, preferring the primary name
        hits: dict[int, Hit] = {}
        for item in root.iter("item"):
            bgg_id = _int(item.get("id"))
            name_element = item.find("name")
            name = _value(name_element)
            if not bgg_id or bgg_id <= 0 or not name:
                continue
            year = _int(_value(item.find("yearpublished")))
            expansion = item.get("type") == "boardgameexpansion"
            primary = name_element is not None and name_element.get("type") == "primary"
            names: tuple[str, ...] = (name,)
            if known := hits.get(bgg_id):
                names = tuple(dict.fromkeys((*known.names, name)))
                name = name if primary else known.name
                year = known.year or year
                expansion = known.expansion or expansion
            hits[bgg_id] = Hit(bgg_id, name, year, expansion, names)
        found = list(hits.values())[:MAX_HITS]
        with self._lock:
            self._cache = {k: v for k, v in self._cache.items() if v[0] > now}
            if len(self._cache) < MAX_KEPT:
                self._cache[key] = (now + SEARCH_SECONDS, found)
        return found

    def game(self, bgg_id: int) -> tuple[str, Game]:
        """The answer as received, to be stored, and what the app reads from it."""
        if not 0 < bgg_id < 10**9:
            raise BggError("not_found")
        params = {"id": str(bgg_id), "stats": "1"}
        answer = self._get("/thing?" + urllib.parse.urlencode(params))
        try:
            text = answer.decode("utf-8")
        except UnicodeDecodeError as error:
            raise BggError("unavailable") from error
        game = read_game(text)
        if game is None or game.id != bgg_id:
            raise BggError("not_found")
        return text, game

    def image(self, url: str) -> tuple[bytes, str]:
        """A cover from BGG's picture server, as received, and its file ending."""
        parts = urllib.parse.urlsplit(url)
        api = urllib.parse.urlsplit(self.base)
        from_picture_server = parts.scheme == "https" and parts.hostname in self.image_hosts
        if not from_picture_server and (parts.scheme, parts.netloc) != (api.scheme, api.netloc):
            raise BggError("unavailable")
        # The picture server doesn't need the token, so it isn't sent there
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
        try:
            with self.opener(request, TIMEOUT) as response:
                kind = (response.headers.get("content-type") or "").split(";")[0].strip()
                body = response.read(MAX_IMAGE + 1)
        except urllib.error.HTTPError as error:
            raise BggError("not_found" if error.code in (404, 410) else "unavailable") from error
        except (OSError, ValueError) as error:
            raise BggError("unavailable") from error
        if kind not in IMAGE_TYPES or len(body) > MAX_IMAGE or not body:
            raise BggError("unavailable")
        return body, IMAGE_TYPES[kind]

    def _get(self, path: str) -> bytes:
        if not self.token:
            raise BggError("unavailable")
        with self._turn:
            now = self.clock()
            with self._lock:
                if now < self._blocked_until:
                    raise BggError("limit", int(self._blocked_until - now) + 1)
                wait = self._last + SPACING - now
            if wait > 0:
                self.sleep(wait)
            headers = {
                "User-Agent": USER_AGENT,
                "Accept": "application/xml",
                "Authorization": f"Bearer {self.token}",
            }
            request = urllib.request.Request(self.base + path, headers=headers)  # noqa: S310
            try:
                with self.opener(request, TIMEOUT) as response:
                    status = getattr(response, "status", 200)
                    body = response.read(MAX_ANSWER + 1)
            except urllib.error.HTTPError as error:
                self._done()
                if error.code == 429:
                    retry = error.headers.get("retry-after") if error.headers else None
                    seconds = int(retry) if retry and retry.isdecimal() and len(retry) < 6 else 60
                    with self._lock:
                        self._blocked_until = self.clock() + seconds
                    raise BggError("limit", seconds) from error
                if error.code in (404, 410):
                    raise BggError("not_found") from error
                raise BggError("unavailable") from error
            except (OSError, ValueError) as error:
                self._done()
                raise BggError("unavailable") from error
            self._done()
        if status == 202:  # BGG prepares the answer; asking again later gets it
            raise BggError("busy")
        if len(body) > MAX_ANSWER:
            raise BggError("unavailable")
        return body

    def _done(self) -> None:
        with self._lock:
            self._last = self.clock()


def _xml(data: bytes | str) -> Element:
    try:
        return ElementTree.fromstring(data, forbid_dtd=True)
    except Exception as error:  # damaged answers and refused XML features alike
        raise BggError("unavailable") from error


def _value(element: Element | None) -> str:
    return (element.get("value") or "").strip() if element is not None else ""


def _int(text: str | None) -> int | None:
    text = (text or "").strip()
    return int(text) if re.fullmatch(r"-?[0-9]{1,9}", text) else None


def _float(text: str | None) -> float | None:
    try:
        number = float(text or "")
    except ValueError:
        return None
    return number if number == number and abs(number) < 1e6 else None  # no NaN or infinity


def _positive(number: int | None) -> int | None:
    return number if number and number > 0 else None


def read_game(text: str) -> Game | None:
    """The game in a stored or fresh thing answer; None if it holds no board game."""
    root = _xml(text)
    item = next((i for i in root.iter("item") if i.get("type") in GAME_TYPES), None)
    bgg_id = _int(item.get("id")) if item is not None else None
    if item is None or not bgg_id or bgg_id <= 0:
        return None
    names = item.findall("name")
    primary = next((n for n in names if n.get("type") == "primary"), names[0] if names else None)
    name = _value(primary)
    if not name:
        return None
    ratings = item.find("statistics/ratings")
    weight = _float(_value(ratings.find("averageweight"))) if ratings is not None else None
    weight_votes = _int(_value(ratings.find("numweights"))) if ratings is not None else None
    best, best_votes = _best_players(item)
    language, language_votes = _language(item)
    tags = []
    expands = []
    for link in item.findall("link"):
        link_id = _int(link.get("id"))
        value = (link.get("value") or "").strip()
        if not link_id or link_id <= 0 or not value:
            continue
        kind = {"boardgamemechanic": "mechanic", "boardgamecategory": "category"}.get(
            link.get("type") or ""
        )
        if kind:
            tags.append(Tag(link_id, value, kind))
        elif link.get("type") == "boardgameexpansion" and link.get("inbound") == "true":
            expands.append(link_id)
    image = (item.findtext("image") or "").strip() or None
    thumbnail = (item.findtext("thumbnail") or "").strip() or None
    return Game(
        id=bgg_id,
        name=name,
        year=_positive(_int(_value(item.find("yearpublished")))),
        expansion=item.get("type") == "boardgameexpansion",
        # BGG escapes its descriptions twice (&amp;quot;); decoding the second layer for display
        # changes nothing in the text, which stays stored as received
        description=strip_hidden(html.unescape((item.findtext("description") or "").strip())),
        image=image,
        thumbnail=thumbnail,
        min_players=_positive(_int(_value(item.find("minplayers")))),
        max_players=_positive(_int(_value(item.find("maxplayers")))),
        min_minutes=_positive(_int(_value(item.find("minplaytime")))),
        max_minutes=_positive(_int(_value(item.find("maxplaytime")))),
        min_age=_positive(_int(_value(item.find("minage")))),
        weight=weight if weight is not None and 1 <= weight <= 5 else None,
        weight_votes=max(weight_votes or 0, 0),
        best_players=best,
        best_players_votes=best_votes,
        language_level=language,
        language_votes=language_votes,
        tags=tuple(tags),
        expands=tuple(expands),
    )


def _poll(item: Element, name: str) -> Element | None:
    return next((p for p in item.findall("poll") if p.get("name") == name), None)


def _best_players(item: Element) -> tuple[tuple[int, ...], int]:
    """Player counts where "Best" got more votes than each other answer."""
    poll = _poll(item, "suggested_numplayers")
    if poll is None:
        return (), 0
    best = []
    for results in poll.findall("results"):
        count = _int(results.get("numplayers"))  # "4+" means more than the box says; left out
        votes = {r.get("value"): max(_int(r.get("numvotes")) or 0, 0) for r in results}
        top = votes.get("Best", 0)
        others = (votes.get("Recommended", 0), votes.get("Not Recommended", 0))
        if count and count > 0 and top > 0 and all(top > other for other in others):
            best.append(count)
    return tuple(best), max(_int(poll.get("totalvotes")) or 0, 0)


def _language(item: Element) -> tuple[int | None, int]:
    """The most voted of the five answers, 1 to 5 in the poll's order; a tie takes the lower."""
    poll = _poll(item, "language_dependence")
    results = list(poll.iter("result")) if poll is not None else []
    if len(results) != 5:
        return None, 0
    votes = [max(_int(result.get("numvotes")) or 0, 0) for result in results]
    if not any(votes):
        return None, 0
    return votes.index(max(votes)) + 1, sum(votes)
