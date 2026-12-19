"""Finding the BGG game for a game found on BGDB, to link it without asking (D96).

The find page starts BGG's search for the title next to BGDB's, without waiting for it; the form
for a chosen hit then pairs it with BGG's answer, by then usually at hand.
"""

import logging
import sqlite3
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from casa_ludica import bgdb, bgg, bgg_data

log = logging.getLogger("uvicorn.error")

WAIT_SECONDS = 3  # the longest the form waits for BGG's answer; without it, nothing is paired
_searches = ThreadPoolExecutor(max_workers=2, thread_name_prefix="bgg-search")


def search_ahead(client: bgg.Client, query: str) -> Future[list[bgg.Hit]] | None:
    """Starts BGG's search; its answer is kept by the client for a while."""
    query = " ".join(query.split())[:100]
    return _searches.submit(client.search, query) if client.enabled and query else None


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
    expansion) and, where both say, the same year; and no game here holds it. None when no game
    or several fit."""
    names = {_key(n) for n in (hit.name, hit.original_name) if n}
    fitting = [
        other
        for other in found
        if other.expansion == hit.expansion
        and names & {_key(n) for n in (other.name, *other.names)}
        and (not hit.year or not other.year or hit.year == other.year)
    ]
    if len(fitting) == 1 and bgg_data.owner(database, fitting[0].id) is None:
        return fitting[0]
    return None


def bgg_game_for(
    client: bgg.Client, database: sqlite3.Connection, game: dict[str, Any], query: str
) -> int | None:
    """The BGG game to link a game imported from BGDB to, found with the find page's search."""
    found = _answer(search_ahead(client, query))
    paired = partner(database, bgdb.hit_of(game), found) if found else None
    return paired.id if paired else None
