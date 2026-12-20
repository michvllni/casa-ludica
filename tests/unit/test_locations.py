"""Where the games are kept (D114): the admin's list, the game page and the API."""

from test_games import GAME as FORM
from test_games import add

from casa_ludica import db


def test_the_admin_keeps_a_list_of_places(admin, device):
    assert "No locations yet." in admin.get("/admin/locations").text
    assert 'href="/admin/locations"' in admin.get("/admin").text
    added = admin.post("/admin/locations", data={"name": "  Living   room shelf "})
    assert "Added." in added.text and 'value="Living room shelf"' in added.text
    taken = admin.post("/admin/locations", data={"name": "living ROOM shelf"})
    assert "This location already exists." in taken.text
    for nonsense in ("", "   ", "x" * 41, "bell\a"):
        page = admin.post("/admin/locations", data={"name": nonsense}).text
        assert "A location needs 1 to 40 visible characters." in page
    admin.post("/admin/locations", data={"name": "Basement"})
    renamed = admin.post("/admin/locations/2", data={"name": "Basement, box 2"})
    assert "Renamed." in renamed.text
    assert (
        "already exists"
        in admin.post("/admin/locations/2", data={"name": "Living room shelf"}).text
    )
    page = admin.get("/admin/locations").text
    assert page.index('value="Basement, box 2"') < page.index('value="Living room shelf"')
    # Strangers can't look or change anything
    stranger = device()
    assert "Living room shelf" not in stranger.get("/admin/locations").text
    stranger.post("/admin/locations", data={"name": "Attic"})
    stranger.post("/admin/locations/1/delete")
    assert "Attic" not in admin.get("/admin/locations").text
    assert "Living room shelf" in admin.get("/admin/locations").text


def test_a_game_gets_its_place_on_its_page(app, admin, device):
    add(admin, title="Catan")
    stranger = device()
    assert "Kept at" not in stranger.get("/games/1").text
    assert 'href="/admin/locations"' in admin.get("/games/1").text  # no places yet
    admin.post("/admin/locations", data={"name": "Shelf"})
    admin.post("/admin/locations", data={"name": "Basement"})
    page = admin.get("/games/1").text
    assert '<option value="">No location</option>' in page and "Set location" in page
    assert "Set location" not in stranger.get("/games/1").text

    admin.post("/admin/games/1/location", data={"location_id": "1"})
    assert "Kept at: Shelf" in stranger.get("/games/1").text
    assert '<option value="1" selected>Shelf</option>' in admin.get("/games/1").text
    # Editing the game in its form keeps the place
    admin.post("/admin/games/1", data={**FORM, "title": "Catan 2"})
    assert "Catan 2" in stranger.get("/games/1").text
    assert "Kept at: Shelf" in stranger.get("/games/1").text

    # Nonsense, unknown places and strangers change nothing
    for nonsense in ("x", "-1", "99", "1" * 30):
        admin.post("/admin/games/1/location", data={"location_id": nonsense})
    stranger.post("/admin/games/1/location", data={"location_id": "2"})
    stranger.post("/admin/games/1/location", data={"location_id": ""})
    assert "Kept at: Shelf" in stranger.get("/games/1").text
    admin.post("/admin/games/9/location", data={"location_id": "1"})  # no such game

    # The admin removes the place; deleting a place takes it off its games
    admin.post("/admin/games/1/location", data={"location_id": "2"})
    assert "Kept at: Basement" in stranger.get("/games/1").text
    confirm = admin.get("/admin/locations/2/delete").text
    assert "The 1 games there will have no location afterwards." in confirm
    admin.post("/admin/locations/2/delete")
    assert "Kept at" not in stranger.get("/games/1").text
    connection = db.connect(app.state.database)
    assert connection.execute("SELECT location_id FROM games").fetchone()[0] is None
    connection.close()
    admin.post("/admin/games/1/location", data={"location_id": "1"})
    admin.post("/admin/games/1/location", data={"location_id": ""})
    assert "Kept at" not in stranger.get("/games/1").text
