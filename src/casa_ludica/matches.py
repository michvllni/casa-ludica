"""Keeping a barcode's GameUPC match for a game, and a vote for GameUPC (D89).

With a BGG key the game is then linked to BGG through its API, which brings the cover (D91).
This runs after the page is answered, since BGG and GameUPC may be slow.
"""

import hashlib
import logging
import sqlite3
import threading
from collections.abc import Callable
from contextlib import closing

from fastapi import FastAPI

from casa_ludica import bgg, bgg_data, db, gameupc

log = logging.getLogger("uvicorn.error")


def run_in_background(work: Callable[[], None]) -> None:
    threading.Thread(target=work, daemon=True).start()


def voter_id(token: str) -> str:
    """The same id on every vote from this app, so GameUPC can tell its voters apart; derived
    from the key, it says nothing about the people using the app."""
    return "casa-ludica-" + hashlib.sha256(f"gameupc-voter:{token}".encode()).hexdigest()[:16]


def keep(app: FastAPI, game_id: int, ean: str, bgg_id: int) -> None:
    """Asks for the match to be kept for the game, after the page is answered."""
    app.state.run_later(lambda: _keep(app, game_id, ean, bgg_id))


def _link(
    app: FastAPI,
    database: sqlite3.Connection,
    game_id: int,
    bgg_id: int,
    from_match: bool = True,
) -> None:
    """Never replaces a link made meanwhile: the check is repeated when the link is stored."""
    """Links the game to the BGG game when BGG has a key and the game has no link yet."""
    client: bgg.Client = app.state.bgg
    if not client.enabled or bgg_data.linked(database, game_id) is not None:
        return
    try:
        bgg_data.link(
            database,
            app.state.covers,
            client,
            game_id,
            bgg_id,
            from_match=from_match,
            only_unlinked=True,
        )
    except bgg.BggError as error:  # e.g. another game holds it; the admin can link by hand
        log.warning("BGG: linking game %s to %s skipped (%s)", game_id, bgg_id, error.kind)
    except Exception:
        log.exception("BGG: linking game %s to %s failed", game_id, bgg_id)


def link(app: FastAPI, database: sqlite3.Connection, game_id: int, bgg_id: int) -> None:
    """Links the game to the BGG game unless it is linked already, even meanwhile."""
    _link(app, database, game_id, bgg_id, from_match=False)


def _keep(app: FastAPI, game_id: int, ean: str, bgg_id: int) -> None:
    client: gameupc.Client = app.state.gameupc
    try:
        found = client.kept(ean) or client.lookup(ean)
        suggestion = found.find(bgg_id)
        if suggestion is None:  # never trust a choice GameUPC didn't offer
            return
        with closing(db.connect(app.state.database)) as database:
            kept = bgg_data.save_upc_match(database, game_id, ean, bgg_id)
            token = client.token
            if kept and token:
                client.vote(ean, bgg_id, voter_id(token))
            if kept:
                _link(app, database, game_id, bgg_id)
    except gameupc.GameUpcError as error:
        log.warning("GameUPC: keeping the match for %s failed (%s)", ean, error.kind)
    except Exception:
        log.exception("GameUPC: keeping the match for %s failed", ean)
