"""Keeping a barcode's GameUPC match for a game: BGG's covers, and a vote for GameUPC (D89).

This runs after the page is answered, since BGG's picture server and GameUPC may be slow.
"""

import hashlib
import logging
import threading
from collections.abc import Callable
from contextlib import closing

from fastapi import FastAPI

from casa_ludica import bgg_data, db, gameupc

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


def _keep(app: FastAPI, game_id: int, ean: str, bgg_id: int) -> None:
    client: gameupc.Client = app.state.gameupc
    try:
        found = client.kept(ean) or client.lookup(ean)
        suggestion = found.find(bgg_id)
        if suggestion is None:  # never trust a choice GameUPC didn't offer
            return
        with closing(db.connect(app.state.database)) as database:
            kept = bgg_data.save_upc_match(
                database,
                app.state.covers,
                app.state.bgg,
                game_id,
                ean,
                bgg_id,
                suggestion.image,
                suggestion.thumbnail,
            )
        token = client.token
        if kept and token:
            client.vote(ean, bgg_id, voter_id(token))
    except gameupc.GameUpcError as error:
        log.warning("GameUPC: keeping the match for %s failed (%s)", ean, error.kind)
    except Exception:
        log.exception("GameUPC: keeping the match for %s failed", ean)
