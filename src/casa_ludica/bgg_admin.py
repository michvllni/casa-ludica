"""Admin: link a game to BoardGameGeek, update it from there, or unlink it."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from casa_ludica import bgg, bgg_data, games
from casa_ludica.admin import _require_admin
from casa_ludica.web import Database, Form, redirect, render, text

router = APIRouter(prefix="/admin/games", dependencies=[Depends(_require_admin)])
PAGE_SIZE = 30


def _client(request: Request) -> bgg.Client:
    client: bgg.Client = request.app.state.bgg
    if not client.enabled:
        raise HTTPException(404)
    return client


def _game(database: Database, game_id: int):  # noqa: ANN202
    game = games.find_game(database, game_id)
    if game is None:
        raise HTTPException(404)
    return game


@router.get("/{game_id}/bgg")
async def find_on_bgg(
    request: Request,
    database: Database,
    game_id: int,
    q: Annotated[str | None, Query(max_length=200)] = None,
    page: Annotated[int, Query(ge=1, le=100)] = 1,
) -> Response:
    """Search BGG by title (the game's own by default) to choose the game to link; "in quotes"
    for that exact name. PAGE_SIZE results a page."""
    client = _client(request)
    game = _game(database, game_id)
    query = game["title"] if q is None else q
    return await _page(request, database, client, game, query, page=page)


async def _page(
    request: Request,
    database: Database,
    client: bgg.Client,
    game,  # noqa: ANN001
    query: str,
    error: bgg.BggError | None = None,
    status: int = 200,
    page: int = 1,
) -> Response:
    hits = None
    more = False
    query = " ".join(query.split())[:100]
    if query and error is None:
        try:
            found = await run_in_threadpool(client.search, query)
        except bgg.BggError as problem:
            error = problem
        else:
            page = min(page, max(1, -(-len(found) // PAGE_SIZE)))  # past the end: the last
            hits = found[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
            more = len(found) > page * PAGE_SIZE
    taken = {}
    for hit in hits or []:
        other = bgg_data.owner(database, hit.id)
        if other is not None:
            taken[hit.id] = other
    return render(
        request,
        "admin/bgg_link.html",
        status=status,
        game=game,
        query=query,
        hits=hits,
        taken=taken,
        linked=bgg_data.linked(database, game["id"]),
        bgg_error=error,
        page=page,
        more=more,
    )


async def _link(request: Request, database: Database, game_id: int, bgg_id: int) -> Response:
    client = _client(request)
    game = _game(database, game_id)
    other = bgg_data.owner(database, bgg_id)
    if other is not None and other != game_id:
        return await _page(request, database, client, game, "", bgg.BggError("taken"), status=409)
    covers = request.app.state.covers
    try:
        await run_in_threadpool(bgg_data.link, database, covers, client, game_id, bgg_id)
    except bgg.BggError as error:
        status = 409 if error.kind == "taken" else 502
        return await _page(request, database, client, game, "", error, status=status)
    return redirect(f"/admin/games/{game_id}")


@router.post("/{game_id}/bgg")
async def link(request: Request, database: Database, game_id: int, form: Form) -> Response:
    chosen = text(form, "bgg_id")
    if not chosen.isdecimal() or not 0 < int(chosen) < 10**9:
        raise HTTPException(422)
    return await _link(request, database, game_id, int(chosen))


@router.post("/{game_id}/bgg/refresh")
async def refresh(request: Request, database: Database, game_id: int) -> Response:
    current = bgg_data.linked(database, game_id)
    if current is None:
        return redirect(f"/admin/games/{game_id}")
    return await _link(request, database, game_id, current.bgg_id)


@router.post("/{game_id}/bgg/unlink")
def unlink(request: Request, database: Database, game_id: int) -> Response:
    _game(database, game_id)
    bgg_data.unlink(database, request.app.state.covers, game_id)
    return redirect(f"/admin/games/{game_id}")
