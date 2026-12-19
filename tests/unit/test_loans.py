import re

from test_games import add
from test_lobbies import open_lobby, person
from test_suggest import suggested

from casa_ludica import db


def lobby_titles(page):
    return re.findall(r'<a href="/games/\d+"><strong>(.*?)</strong>', page)


def test_a_lent_game_is_flagged_and_not_suggested_until_back(app, admin, device):
    add(admin, title="Catan")
    add(admin, title="Dixit")
    anna = person(device, "Anna")
    page = admin.get("/games/1").text
    assert "Lend to" in page and '<option value="1">Anna</option>' in page
    assert "Lent to" not in device().get("/games/1").text

    admin.post("/admin/games/1/lend", data={"profile_id": "1"})
    assert "Lent to Anna since" in device().get("/games/1").text
    assert "Returned" in admin.get("/games/1").text
    assert "Lent to Anna" in device().get("/games").text
    me = anna.get("/me").text
    assert "Games you borrowed" in me and '<a href="/games/1">Catan</a>' in me
    assert suggested(anna.get("/suggest?players=3").text) == ["Dixit"]
    code = open_lobby(anna, count="5")
    assert lobby_titles(anna.get(f"/lobbies/{code}/games").text) == ["Dixit"]

    admin.post("/admin/games/1/return")
    assert "Lent to" not in device().get("/games").text
    assert "Games you borrowed" not in anna.get("/me").text
    assert suggested(anna.get("/suggest?players=3").text) == ["Catan", "Dixit"]
    connection = db.connect(app.state.database)
    loans = connection.execute("SELECT profile_id, returned_on IS NOT NULL FROM loans").fetchall()
    connection.close()
    assert [tuple(row) for row in loans] == [(1, 1)]  # kept for the history


def test_only_the_admin_lends_and_only_once(app, admin, device):
    add(admin, title="Catan")
    person(device, "Anna")
    person(device, "Bo")
    stranger = device()
    stranger.post("/admin/games/1/lend", data={"profile_id": "1"})
    assert "Lent to" not in stranger.get("/games/1").text
    for nonsense in ("", "x", "-1", "99", "1" * 30):
        admin.post("/admin/games/1/lend", data={"profile_id": nonsense})
    assert "Lent to" not in stranger.get("/games/1").text
    admin.post("/admin/games/1/lend", data={"profile_id": "1"})
    admin.post("/admin/games/1/lend", data={"profile_id": "2"})  # away already: refused
    assert "Lent to Anna" in stranger.get("/games/1").text
    stranger.post("/admin/games/1/return")
    assert "Lent to Anna" in stranger.get("/games/1").text
    # A game that isn't there: nothing is lent
    admin.post("/admin/games/9/lend", data={"profile_id": "1"})
    connection = db.connect(app.state.database)
    assert connection.execute("SELECT count(*) FROM loans").fetchone()[0] == 1
    connection.close()


def test_an_old_guest_with_a_game_stays(app, admin, device):
    add(admin, title="Catan")
    host = person(device, "Anna")
    code = open_lobby(host)
    device().post(f"/lobbies/{code}/guest", data={"name": "Borrower"})
    device().post(f"/lobbies/{code}/guest", data={"name": "Gone"})
    admin.post("/admin/games/1/lend", data={"profile_id": "2"})
    connection = db.connect(app.state.database)
    with connection:
        connection.execute("UPDATE profiles SET created_at = datetime('now', '-31 days')")
    open_lobby(host)
    names = [row[0] for row in connection.execute("SELECT name FROM profiles ORDER BY name")]
    connection.close()
    assert names == ["Anna", "Borrower"]


def test_lending_before_and_during_a_vote(admin, device):
    from test_lobby_suggest import game_id, setup, suggest  # noqa: PLC0415
    from test_voting import game_ids  # noqa: PLC0415

    code, (anna, bo) = setup(admin, device)
    extra = game_id(anna.get(f"/lobbies/{code}/games").text, "Game 5")
    suggest(bo, code, extra)
    assert "Also suggested" in anna.get(f"/lobbies/{code}").text
    # Lent before the vote: it goes from the lobby at once, not only when voting starts
    admin.post(f"/admin/games/{extra}/lend", data={"profile_id": "1"})
    assert "Also suggested" not in anna.get(f"/lobbies/{code}").text
    anna.post(f"/lobbies/{code}/start")
    shown = game_ids(anna.get(f"/lobbies/{code}").text)
    assert len(shown) == 2 and extra not in shown
    # Lent during the vote: the vote keeps its games
    admin.post(f"/admin/games/{shown[0]}/lend", data={"profile_id": "2"})
    assert game_ids(anna.get(f"/lobbies/{code}").text) == shown


def test_a_profile_with_a_game_cant_be_deleted(admin, device):
    add(admin, title="Catan")
    anna = person(device, "Anna")
    admin.post("/admin/games/1/lend", data={"profile_id": "1"})
    page = admin.get("/admin/profiles/1").text
    assert "Still has these games" in page and "Catan" in page
    assert 'value="delete"' not in page
    admin.post("/admin/profiles/1", data={"action": "delete"})
    assert "Anna" in admin.get("/admin/profiles").text
    admin.post("/admin/games/1/return")
    admin.post("/admin/profiles/1", data={"action": "delete"})
    assert "Anna" not in admin.get("/admin/profiles").text
    assert anna.get("/me").url.path == "/"


def test_a_lent_expansion_is_marked_on_its_base_game(admin, device):
    add(admin, title="Catan")
    add(admin, title="Seafarers", base_game_id="1")
    person(device, "Anna")
    admin.post("/admin/games/2/lend", data={"profile_id": "1"})
    assert "Lent to Anna" in device().get("/games/1").text
    admin.post("/admin/games/1/lend", data={"profile_id": "²"})  # not a number: ignored
    assert "Lent to Anna since" not in device().get("/games/1").text
