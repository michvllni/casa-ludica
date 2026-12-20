"""Admin: the list of places where games are kept, and a game's place from its page (D114)."""

from fastapi import APIRouter, Depends, Request, Response

from casa_ludica.admin import RowId, _require_admin
from casa_ludica.locations import add, all_locations, clean, delete, find, place, rename
from casa_ludica.web import Database, Form, redirect, render, text

router = APIRouter(prefix="/admin", dependencies=[Depends(_require_admin)])


@router.get("/locations")
def list_page(request: Request, database: Database, saved: str = "") -> Response:
    return render(request, "admin/locations.html", locations=all_locations(database), saved=saved)


@router.post("/locations")
def add_location(database: Database, form: Form) -> Response:
    name = clean(text(form, "name"))
    if name is None:
        return redirect("/admin/locations?saved=error")
    if add(database, name) is None:
        return redirect("/admin/locations?saved=taken")
    return redirect("/admin/locations?saved=added")


@router.post("/locations/{location_id}")
def rename_location(database: Database, form: Form, location_id: RowId) -> Response:
    name = clean(text(form, "name"))
    if name is None:
        return redirect("/admin/locations?saved=error")
    result = rename(database, location_id, name)
    if result is None:
        return redirect("/admin/locations")
    return redirect(f"/admin/locations?saved={'renamed' if result else 'taken'}")


@router.get("/locations/{location_id}/delete")
def confirm_delete(request: Request, database: Database, location_id: RowId) -> Response:
    location = find(database, location_id)
    if not location:
        return redirect("/admin/locations")
    return render(request, "admin/delete_location.html", location=location)


@router.post("/locations/{location_id}/delete")
def delete_location(database: Database, location_id: RowId) -> Response:
    delete(database, location_id)
    return redirect("/admin/locations?saved=deleted")


@router.post("/games/{game_id}/location")
def place_game(database: Database, form: Form, game_id: RowId) -> Response:
    """Puts a game in a place from its page; an empty choice means no place."""
    chosen = text(form, "location_id")
    if chosen == "":
        place(database, game_id, None)
    elif not (
        chosen.isascii()
        and chosen.isdecimal()
        and 0 < int(chosen) < 2**63
        and place(database, game_id, int(chosen))
    ):
        # The place was deleted meanwhile (or the game: then the page sends on to the list)
        return redirect(f"/games/{game_id}?location=gone")
    return redirect(f"/games/{game_id}")
