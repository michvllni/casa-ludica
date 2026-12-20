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
    assert "Location: " not in stranger.get("/games/1").text
    assert 'href="/admin/locations"' in admin.get("/games/1").text  # no places yet
    admin.post("/admin/locations", data={"name": "Shelf"})
    admin.post("/admin/locations", data={"name": "Basement"})
    page = admin.get("/games/1").text
    assert '<option value="">No location</option>' in page and "Set location" in page
    assert "Set location" not in stranger.get("/games/1").text

    admin.post("/admin/games/1/location", data={"location_id": "1"})
    assert "Location: Shelf" in stranger.get("/games/1").text
    assert '<option value="1" selected>Shelf</option>' in admin.get("/games/1").text
    # Editing the game in its form keeps the place
    admin.post("/admin/games/1", data={**FORM, "title": "Catan 2"})
    assert "Catan 2" in stranger.get("/games/1").text
    assert "Location: Shelf" in stranger.get("/games/1").text

    # Nonsense, unknown places and strangers change nothing
    for nonsense in ("x", "-1", "99", "1" * 30):
        admin.post("/admin/games/1/location", data={"location_id": nonsense})
    stranger.post("/admin/games/1/location", data={"location_id": "2"})
    stranger.post("/admin/games/1/location", data={"location_id": ""})
    assert "Location: Shelf" in stranger.get("/games/1").text
    admin.post("/admin/games/9/location", data={"location_id": "1"})  # no such game
    gone = admin.post("/admin/games/1/location", data={"location_id": "99"})
    assert "This location no longer exists." in gone.text
    assert "no longer exists" not in admin.get("/games/1").text
    assert "no longer exists" not in stranger.get("/games/1?location=gone").text

    # The admin removes the place; deleting a place takes it off its games
    admin.post("/admin/games/1/location", data={"location_id": "2"})
    assert "Location: Basement" in stranger.get("/games/1").text
    confirm = admin.get("/admin/locations/2/delete").text
    assert "The game there will have no location afterwards." in confirm
    admin.post("/admin/locations/2/delete")
    assert "Location: " not in stranger.get("/games/1").text
    connection = db.connect(app.state.database)
    assert connection.execute("SELECT location_id FROM games").fetchone()[0] is None
    connection.close()
    admin.post("/admin/games/1/location", data={"location_id": "1"})
    admin.post("/admin/games/1/location", data={"location_id": ""})
    assert "Location: " not in stranger.get("/games/1").text


def test_the_migration_keeps_existing_games(tmp_path):
    """0027 on a collection that has games already: they keep everything and have no place."""
    import shutil
    from contextlib import closing

    old = tmp_path / "old"
    old.mkdir()
    for migration in sorted(db.MIGRATIONS_DIR.glob("*.sql")):
        if int(migration.name[:4]) <= 26:
            shutil.copy(migration, old)
    path = tmp_path / "casa-ludica.db"
    assert db.migrate(path, old) == 26
    with closing(db.connect(path)) as database, database:
        database.execute(
            "INSERT INTO games (title, min_players, max_players, min_minutes, max_minutes)"
            " VALUES ('Catan', 3, 4, 60, 120)"
        )
    assert db.migrate(path) >= 27
    with closing(db.connect(path)) as database:
        row = database.execute("SELECT title, location_id FROM games").fetchone()
    assert tuple(row) == ("Catan", None)
