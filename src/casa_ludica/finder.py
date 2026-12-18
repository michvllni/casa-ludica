"""Admin: find a game to add, by title or by barcode."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from casa_ludica import bgdb, bgg_data, games, gameupc, importer, matches, scanning
from casa_ludica.admin import _require_admin
from casa_ludica.web import Database, Form, redirect, render, text

router = APIRouter(prefix="/admin", dependencies=[Depends(_require_admin)])
log = logging.getLogger("uvicorn.error")

Typed = Annotated[str, Query(max_length=200)]


@router.get("/games/find")
def find_game(
    request: Request, database: Database, q: Typed = "", ean: Typed = "", bgg: Typed = ""
) -> Response:
    """The lookup chain: barcodes saved here, then GameUPC (with a key), then BGDB, then a
    search by title."""
    return _find_page(request, database, q, ean, bgg)


def _suggestions(
    request: Request, database: Database, code: str
) -> tuple[list[dict[str, object]], bool, str | None]:
    """GameUPC's suggestions for a barcode, each with the game in the collection it already is;
    whether they are verified; and what went wrong, if anything."""
    client: gameupc.Client = request.app.state.gameupc
    if not client.enabled:
        return [], False, None
    try:
        found = client.lookup(code)
    except gameupc.GameUpcError as error:
        return [], False, error.kind
    except Exception:  # GameUPC comes first, so nothing it does may stop the BGDB fallback
        log.exception("GameUPC: looking up %s failed", code)
        return [], False, "unavailable"
    shown = []
    for suggestion in found.suggestions:
        game_id = bgg_data.known_as(database, suggestion.bgg_id)
        owner = games.find_game(database, game_id) if game_id else None
        shown.append({"s": suggestion, "owner": owner})
    return shown, found.verified, None


def _find_page(
    request: Request,
    database: Database,
    q: str = "",
    ean: str = "",
    bgg: str = "",
    **extra: object,
) -> Response:
    client: bgdb.Client = request.app.state.bgdb
    upc: gameupc.Client = request.app.state.gameupc
    query = " ".join(q.split())[:100]
    context: dict[str, object] = {
        "suggestions": [],
        "verified": False,
        "upc_error": None,
        "chosen": None,
        "query": query,
        "typed_ean": ean.strip()[:40],
        "ean": None,
        "hits": None,
        "local": None,
        "unknown_barcode": False,
        "invalid_barcode": False,
        "source_error": None,
        "scan_problem": None,
        **extra,
    }
    code = bgdb.valid_ean(ean) if ean.strip() else None
    try:
        if ean.strip() and not code:
            context["invalid_barcode"] = True
        elif code and not query:
            context["ean"] = code
            context["local"] = importer.game_with_barcode(database, code)
            if not context["local"]:
                shown, verified, problem = _suggestions(request, database, code)
                context |= {"suggestions": shown, "verified": verified, "upc_error": problem}
                if not shown:  # BGDB is the fallback when GameUPC is off or knows nothing
                    context["hits"] = client.barcode(code)
                    context["unknown_barcode"] = not context["hits"]
        elif query:
            context["ean"] = code  # kept from a barcode looked up before
            if code and bgg.isdecimal() and len(bgg) <= 9 and upc.enabled:
                # Usually kept from the barcode's lookup; asked again after a restart
                try:
                    found = upc.lookup(code)
                except gameupc.GameUpcError:
                    found = None
                context["chosen"] = found.find(int(bgg)) if found else None
            context["hits"] = client.search(query, importer.LANGUAGE)
    except bgdb.BgdbError as error:
        context["source_error"] = error
    return render(
        request,
        "admin/find_game.html",
        owned=importer.collection_ids(database),
        collection=games.all_games(database),
        lookups_left=client.lookups_left,
        lookups_limit=client.lookups_limit,
        **context,
    )


@router.get("/games/upc-picture")
def upc_picture(request: Request, ean: Typed = "", bgg: Typed = "") -> Response:
    """The small cover of one of GameUPC's suggestions, fetched by the server: BGG's rules allow
    only server-side requests (PROJECT.md), and only pictures GameUPC suggested are fetched."""
    found = request.app.state.gameupc.kept(ean) if bgg.isdecimal() and len(bgg) <= 9 else None
    suggestion = found.find(int(bgg)) if found else None
    if not suggestion or not suggestion.thumbnail:
        return Response(status_code=404)
    try:
        picture, ending = request.app.state.bgg.image(suggestion.thumbnail)
    except bgg.BggError:
        return Response(status_code=404)
    kind = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}[ending]
    return Response(picture, media_type=kind, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/games/scan")
def reopened_scan_form() -> Response:
    return redirect("/admin/games/find")


@router.post("/games/scan")
async def scan_barcode(request: Request, database: Database, form: Form) -> Response:
    """A photo of the barcode, from the phone's camera; then on as if it had been typed."""
    photo = form.get("photo")
    if not isinstance(photo, UploadFile) or not photo.filename:
        return redirect("/admin/games/find")
    try:
        # Reading takes a moment; the other requests go on meanwhile
        code = await run_in_threadpool(scanning.read_barcode, photo.file)
    except scanning.ScanError:
        code, problem = None, "scan_not_a_photo"
    else:
        problem = "scan_nothing_found"
    if code:
        return redirect(f"/admin/games/find?ean={code}")
    return await run_in_threadpool(_find_page, request, database, scan_problem=problem)


@router.get("/barcodes")
def reopened_barcode_form() -> Response:
    return redirect("/admin/games/find")


@router.post("/barcodes")
def save_barcode(request: Request, database: Database, form: Form) -> Response:
    """Confirms that a barcode belongs to a game in the collection."""
    ean = bgdb.valid_ean(text(form, "ean"))
    game_id = text(form, "game_id")
    bgg_id = text(form, "bgg")
    if not ean or not game_id.isdecimal() or len(game_id) > 18:
        return redirect("/admin/games/find")
    with database:
        database.execute(
            "INSERT INTO barcodes (ean, game_id) SELECT ?, id FROM games WHERE id = ?"
            " ON CONFLICT DO NOTHING",
            (ean, int(game_id)),
        )
    owner = importer.game_with_barcode(database, ean)
    # The game GameUPC suggested is noted for it, with BGG's cover (D89)
    chosen = bgg_id.isdecimal() and len(bgg_id) <= 9 and int(bgg_id) > 0
    if owner and owner["id"] == int(game_id) and chosen and request.app.state.gameupc.enabled:
        matches.keep(request.app, owner["id"], ean, int(bgg_id))
    return redirect(f"/games/{owner['id']}" if owner else "/admin/games/find")
