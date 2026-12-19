"""Finding the BGG game for a game found on BGDB, to link it without asking (D96).

The find page starts BGG's search for the title next to BGDB's, without waiting for it. The form
for a chosen hit remembers it with that search; once the game is saved, a background job waits
for BGG's answer, pairs the hit with it and links the game. No page ever waits for BGG.
"""

import logging
import sqlite3
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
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
# BGDB id -> (the hit, the find page's search)
_chosen: dict[str, tuple[bgdb.Hit, str]] = {}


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


def _answer(search: Future[list[bgg.Hit]] | None) -> list[bgg.Hit]:
    if search is None:
        return []
    try:
        return search.result(timeout=WAIT_SECONDS)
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


def remember(client: bgg.Client, bgdb_id: str, game: dict[str, Any], query: str) -> None:
    """Notes the BGDB game chosen from a title search, for pairing once it is saved."""
    if not client.enabled or not query:
        return
    with _pending_lock:
        _chosen.pop(bgdb_id, None)
        _chosen[bgdb_id] = (bgdb.hit_of(game), query)
        while len(_chosen) > REMEMBERED:
            del _chosen[next(iter(_chosen))]
    search_ahead(client, query)


def link_after_saving(app: FastAPI, game_id: int, bgdb_id: str) -> None:
    """Links the new game to BGG's game for its BGDB hit, where exactly one fits, in the
    background."""
    with _pending_lock:
        chosen = _chosen.pop(bgdb_id, None)
    client: bgg.Client = app.state.bgg
    if chosen is None or not client.enabled:
        return
    hit, query = chosen

    def work() -> None:
        # Joins the find page's search; when too many wait, asks the client itself, which
        # answers from its cache or waits its turn (fine in the background)
        search = search_ahead(client, query) or _searches.submit(client.search, query)
        found = _answer(search)
        with closing(db.connect(app.state.database)) as database:
            paired = partner(database, hit, found) if found else None
            if paired is not None:
                matches.link(app, database, game_id, paired.id)

    app.state.run_later(work)
