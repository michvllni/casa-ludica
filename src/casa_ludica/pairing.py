"""Finding the BGG game for a game found on BGDB, to link it without asking (D96).

The form for a game chosen from a title search remembers it and starts BGG's exact search for
its names (original first), so broad titles don't drown it. A script on the form asks for BGG's
cover, which pairs the game and shows the cover once BGG has answered (D97). Once the game is
saved, a background job links it, pairing first if the cover didn't. No page waits for BGG.
"""

import logging
import sqlite3
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI

from casa_ludica import bgdb, bgg, bgg_data, db, matches

log = logging.getLogger("uvicorn.error")

# The longest the background job waits for BGG's answer; without one, nothing is paired
WAIT_SECONDS = 30
REMEMBERED = 50  # chosen hits kept for saving; the oldest go first
MAX_PENDING = 3  # searches waiting for BGG; more are not started, so other BGG requests go on
# One worker: BGG is asked one request at a time anyway
_searches = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bgg-search")
_pending: dict[str, Future[list[bgg.Hit]]] = {}
_pending_lock = threading.Lock()


@dataclass
class _Chosen:
    hit: bgdb.Hit
    bgg_id: int | None = None  # paired already, for the cover
    image: str | None = None  # BGG's cover address, once looked up


_chosen: dict[str, _Chosen] = {}  # by BGDB id


def search_ahead(client: bgg.Client, query: str) -> Future[list[bgg.Hit]] | None:
    """Starts BGG's search, or joins the same search already under way. Its answer is kept by
    the client for a while."""
    query = " ".join(query.split())[:100]
    if not client.enabled or not query:
        return None
    key = query.casefold()
    with _pending_lock:
        if (running := _pending.get(key)) is not None:
            return running
        if len(_pending) >= MAX_PENDING:
            return None
        search = _searches.submit(client.search, query)
        _pending[key] = search
    search.add_done_callback(lambda _: _forget(key, search))
    return search


def _forget(key: str, search: Future[list[bgg.Hit]]) -> None:
    with _pending_lock:
        if _pending.get(key) is search:
            del _pending[key]


def _answer(search: Future[list[bgg.Hit]] | None, wait: float = WAIT_SECONDS) -> list[bgg.Hit]:
    if search is None:
        return []
    try:
        return search.result(timeout=max(wait, 0))
    except bgg.BggError as error:
        log.warning("BGG: searching next to BGDB failed (%s)", error.kind)
    except TimeoutError:
        log.warning("BGG: no answer to the search in time")
    except Exception:
        log.exception("BGG: searching next to BGDB failed")
    return []


def _key(name: str) -> str:
    return " ".join("".join(c if c.isalnum() else " " for c in name.casefold()).split())


def partner(database: sqlite3.Connection, hit: bgdb.Hit, found: list[bgg.Hit]) -> bgg.Hit | None:
    """The one BGG game that fits the BGDB hit: one of its names, the same kind (game or
    expansion) and the same year; and no game here holds it. None when no game or several fit,
    when a year is missing, or when BGG's answer may have been cut off: a wrong link is worse
    than none."""
    names = {_key(n) for n in (hit.name, hit.original_name) if n} - {""}
    if not names or not hit.year or len(found) >= bgg.MAX_HITS:
        return None
    fitting = [
        other
        for other in found
        if other.expansion == hit.expansion
        and other.year == hit.year
        and names & {_key(n) for n in (other.name, *other.names)}
    ]
    if len(fitting) == 1 and bgg_data.owner(database, fitting[0].id) is None:
        return fitting[0]
    return None


def _searches_for(hit: bgdb.Hit) -> list[str]:
    """BGG's exact searches for the hit's names, the original first."""
    names = (hit.original_name, hit.name)
    # Cut before quoting, so the closing quote survives the search's length limit
    return list(dict.fromkeys(f'"{n.strip()[:98]}"' for n in names if n and n.strip()))


def remember(client: bgg.Client, bgdb_id: str, game: dict[str, Any]) -> None:
    """Notes the BGDB game chosen from a title search and starts BGG's searches for it."""
    chosen = _Chosen(bgdb.hit_of(game))
    if not client.enabled or not chosen.hit.year:  # without a year, nothing pairs
        return
    with _pending_lock:
        _chosen.pop(bgdb_id, None)
        _chosen[bgdb_id] = chosen
        while len(_chosen) > REMEMBERED:
            del _chosen[next(iter(_chosen))]
    for query in _searches_for(chosen.hit):
        search_ahead(client, query)


def remembered(bgdb_id: str) -> bool:
    with _pending_lock:
        return bgdb_id in _chosen


def link_after_saving(app: FastAPI, game_id: int, bgdb_id: str) -> None:
    """Links the new game to BGG's game for its BGDB hit, where exactly one fits, in the
    background."""
    with _pending_lock:
        chosen = _chosen.pop(bgdb_id, None)
    client: bgg.Client = app.state.bgg
    if chosen is None or not client.enabled:
        return

    def work() -> None:
        with closing(db.connect(app.state.database)) as database:
            bgg_id = chosen.bgg_id or _pair(client, database, chosen)
            if bgg_id is not None:
                matches.link(app, database, game_id, bgg_id)

    app.state.run_later(work)


def _pair(
    client: bgg.Client,
    database: sqlite3.Connection,
    chosen: _Chosen,
    deadline: float | None = None,
) -> int | None:
    """With a deadline (for the cover), only searches already tracked or startable are joined,
    and none is waited for past it; without, in the background, the client is asked itself
    when too many wait, answering from its cache or waiting its turn."""
    found: dict[int, bgg.Hit] = {}
    for query in _searches_for(chosen.hit):
        search = search_ahead(client, query)
        if search is None and deadline is not None:
            return None
        search = search or _searches.submit(client.search, query)
        wait = WAIT_SECONDS if deadline is None else deadline - time.monotonic()
        hits = _answer(search, wait)
        if len(hits) >= bgg.MAX_HITS:
            return None  # cut off: the right game may be missing
        for hit in hits:
            found.setdefault(hit.id, hit)
    paired = partner(database, chosen.hit, list(found.values())) if found else None
    return paired.id if paired else None


COVER_SECONDS = 25  # the longest a cover request may take, so it never holds a worker long


def cover(app: FastAPI, bgdb_id: str) -> tuple[bytes, str] | None:
    """BGG's cover for the chosen BGDB game, as received, and its file ending; None without a
    clear pair or a cover, or when BGG is too slow. Waits for BGG, so it is asked for by a
    script, never by a page. The picture isn't kept: the browser keeps it for a while."""
    deadline = time.monotonic() + COVER_SECONDS
    with _pending_lock:
        chosen = _chosen.get(bgdb_id)
    client: bgg.Client = app.state.bgg
    if chosen is None or not client.enabled:
        return None
    if chosen.image is None:
        with closing(db.connect(app.state.database)) as database:
            bgg_id = chosen.bgg_id or _pair(client, database, chosen, deadline)
        if bgg_id is None:
            return None
        chosen.bgg_id = bgg_id
        if deadline - time.monotonic() < bgg.SPACING + 5:
            return None  # no time left to ask BGG for the game
        try:
            _, game = client.game(bgg_id)
        except bgg.BggError as error:
            log.warning("BGG: no cover for %s (%s)", bgg_id, error.kind)
            return None
        chosen.image = game.image or ""
    if not chosen.image:
        return None
    try:
        return client.image(chosen.image)
    except bgg.BggError as error:
        log.warning("BGG: no cover for %s (%s)", chosen.bgg_id, error.kind)
        return None
