"""Admin: find a game to add, by title or by barcode."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from casa_ludica import bgdb, games, importer, scanning
from casa_ludica.admin import _require_admin
from casa_ludica.web import Database, Form, redirect, render, text

router = APIRouter(prefix="/admin", dependencies=[Depends(_require_admin)])

Typed = Annotated[str, Query(max_length=200)]


@router.get("/games/find")
def find_game(request: Request, database: Database, q: Typed = "", ean: Typed = "") -> Response:
    """The lookup chain: barcodes saved here, then BGDB, then a search by title."""
    return _find_page(request, database, q, ean)


def _find_page(
    request: Request, database: Database, q: str = "", ean: str = "", **extra: object
) -> Response:
    client: bgdb.Client = request.app.state.bgdb
    query = " ".join(q.split())[:100]
    context: dict[str, object] = {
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
                context["hits"] = client.barcode(code)
                context["unknown_barcode"] = not context["hits"]
        elif query:
            context["ean"] = code  # kept from a barcode BGDB didn't know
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
def save_barcode(database: Database, form: Form) -> Response:
    """Confirms that a barcode belongs to a game in the collection."""
    ean = bgdb.valid_ean(text(form, "ean"))
    game_id = text(form, "game_id")
    if not ean or not game_id.isdecimal() or len(game_id) > 18:
        return redirect("/admin/games/find")
    with database:
        database.execute(
            "INSERT INTO barcodes (ean, game_id) SELECT ?, id FROM games WHERE id = ?"
            " ON CONFLICT DO NOTHING",
            (ean, int(game_id)),
        )
    owner = importer.game_with_barcode(database, ean)
    return redirect(f"/games/{owner['id']}" if owner else "/admin/games/find")
