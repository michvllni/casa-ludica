import re

import pytest
from test_games import add

CODE = re.compile(r"/lobbies/([A-Z]{4})$")


def person(device, name, **preferences):
    phone = device()
    phone.post("/profiles", data={"name": name})
    if preferences:
        phone.post("/me", data=preferences)
    return phone


def open_lobby(phone, **settings):
    response = phone.post("/lobbies", data=settings)
    return CODE.search(str(response.url))[1]


def members(page):
    return re.findall(
        r"<li>([^<]+?)(?: <small>|</li>)", page.split('class="member-list"')[1].split("</ul>")[0]
    )


def version(app, code):
    from casa_ludica import db  # noqa: PLC0415

    connection = db.connect(app.state.database)
    try:
        return connection.execute("SELECT version FROM lobbies WHERE code = ?", (code,)).fetchone()[
            0
        ]
    finally:
        connection.close()


def test_opening_needs_a_profile(device):
    assert device().post("/lobbies").url.path == "/"
    assert "Choose your profile first" in device().get("/lobbies").text


def test_open_join_leave(app, device):
    anna = person(device, "Anna")
    code = open_lobby(anna)
    assert CODE.fullmatch(f"/lobbies/{code}")
    assert members(anna.get(f"/lobbies/{code}").text) == ["Anna"]
    assert "Anna" in anna.get("/lobbies").text  # listed as open

    bo = person(device, "Bo")
    page = bo.get(f"/lobbies/{code}").text
    assert "Join as Bo" in page
    before = version(app, code)
    bo.post(f"/lobbies/{code}/join")
    bo.post(f"/lobbies/{code}/join")  # twice changes nothing
    assert version(app, code) == before + 1
    assert members(anna.get(f"/lobbies/{code}/live").text) == ["Anna", "Bo"]

    bo.post(f"/lobbies/{code}/leave")
    assert members(anna.get(f"/lobbies/{code}").text) == ["Anna"]
    assert version(app, code) == before + 2


def test_join_by_code_ignores_case_and_spaces(device):
    code = open_lobby(person(device, "Anna"))
    phone = device()
    assert phone.get(f"/lobbies/join?code= {code.lower()} ").url.path == f"/lobbies/{code}"
    assert phone.get("/lobbies/join?code=ZZZZ").url.query == b"missing=1"
    assert phone.get(f"/lobbies/{code.lower()}").url.path == f"/lobbies/{code}"


@pytest.mark.parametrize("code", ["ZZZZ", "abc", "IIII", "A" * 50, "%00"])
def test_unknown_lobby(device, code):
    response = device().get(f"/lobbies/{code}")
    assert response.status_code == 404
    assert "Lobby ended" in response.text


def test_suggestions_follow_the_members(admin, device):
    add(admin, title="Dice game", min_players="1", tag="1")
    add(admin, title="Card game", min_players="1", tag="2")
    anna = person(device, "Anna", **{"trait-3": "5"})
    code = open_lobby(anna, count="2")
    assert re.findall(r"<strong>(.*?)</strong>", anna.get(f"/lobbies/{code}/live").text)[:2] == [
        "Dice game",
        "Card game",
    ]
    bo = person(device, "Bo", **{"trait-4": "5", "trait-3": "0", "no-thanks-3": "1"})
    bo.post(f"/lobbies/{code}/join")
    page = anna.get(f"/lobbies/{code}/live").text
    assert page.index("Card game") < page.index("Below the line") < page.index("Dice game")
    assert "Suggestions for 2 players" in page


def test_only_the_host_changes_settings_and_closes(admin, device):
    for n in range(5):
        add(admin, title=f"Game {n}", min_players="1", min_minutes="30", max_minutes="30")
    anna = person(device, "Anna")
    code = open_lobby(anna, minutes="60", count="4", complexity="2.5")
    bo = person(device, "Bo")
    bo.post(f"/lobbies/{code}/join")
    assert "Settings" not in bo.get(f"/lobbies/{code}").text
    bo.post(f"/lobbies/{code}/settings", data={"count": "1"})
    bo.post(f"/lobbies/{code}/close")
    page = anna.get(f"/lobbies/{code}").text
    assert len(re.findall(r'<a href="/games/\d+"><strong>', page)) == 4
    assert (
        'name="complexity" type="number" inputmode="decimal" min="0" max="5" step="0.5" value="2.5"'
        in page
    )

    anna.post(f"/lobbies/{code}/settings", data={"count": "2", "minutes": "15", "players": "x"})
    page = anna.get(f"/lobbies/{code}").text
    assert "No game fits" in page  # every game takes 30 minutes
    anna.post(f"/lobbies/{code}/settings", data={"count": "2"})
    assert len(re.findall(r'<a href="/games/\d+"><strong>', anna.get(f"/lobbies/{code}").text)) == 2

    anna.post(f"/lobbies/{code}/close")
    assert bo.get(f"/lobbies/{code}").status_code == 404
    assert code not in bo.get("/lobbies").text


def test_lobbies_expire_after_12_hours(app, device):
    from casa_ludica import db  # noqa: PLC0415

    anna = person(device, "Anna")
    code = open_lobby(anna)
    connection = db.connect(app.state.database)
    with connection:
        connection.execute("UPDATE lobbies SET created_at = datetime('now', '-13 hours')")
    connection.close()
    assert anna.get(f"/lobbies/{code}").status_code == 404
    assert anna.post(f"/lobbies/{code}/join").url.query == b"missing=1"


def test_events_report_versions_and_the_end(app, device):
    anna = person(device, "Anna")
    code = open_lobby(anna)
    app.state.lobby_stream_seconds = 0.5
    body = anna.get(f"/lobbies/{code}/events").text
    assert body.startswith("retry: 2000")
    assert "event: version\ndata: 0\n" in body
    anna.post(f"/lobbies/{code}/close")
    assert "event: gone" in anna.get(f"/lobbies/{code}/events").text
    assert "event: gone" in anna.get("/lobbies/QQQQ/events").text


def test_deleting_a_profile_keeps_the_lobby(admin, app, device):
    anna = person(device, "Anna")
    code = open_lobby(anna)
    bo = person(device, "Bo")
    bo.post(f"/lobbies/{code}/join")
    before = version(app, code)
    admin.post("/admin/profiles/1", data={"action": "delete"})
    page = bo.get(f"/lobbies/{code}").text
    assert members(page) == ["Bo"]
    assert version(app, code) == before + 1
    assert "Settings" in page  # Bo took over


def test_host_leaving_hands_over_and_last_one_closes(app, device):
    anna = person(device, "Anna")
    code = open_lobby(anna)
    bo, cleo = person(device, "Bo"), person(device, "Cleo")
    bo.post(f"/lobbies/{code}/join")
    cleo.post(f"/lobbies/{code}/join")
    anna.post(f"/lobbies/{code}/leave")
    assert "Settings" in bo.get(f"/lobbies/{code}").text
    assert "Settings" not in cleo.get(f"/lobbies/{code}").text
    assert "by Bo" in cleo.get("/lobbies").text
    bo.post(f"/lobbies/{code}/leave")
    cleo.post(f"/lobbies/{code}/leave")
    assert cleo.get(f"/lobbies/{code}").status_code == 404


def test_opening_clears_old_lobbies(app, device):
    from casa_ludica import db  # noqa: PLC0415

    anna = person(device, "Anna")
    old = open_lobby(anna)
    closed = open_lobby(anna)
    anna.post(f"/lobbies/{closed}/close")
    connection = db.connect(app.state.database)
    with connection:
        connection.execute(
            "UPDATE lobbies SET created_at = datetime('now', '-13 hours') WHERE code = ?", (old,)
        )
    open_lobby(anna)
    codes = [row[0] for row in connection.execute("SELECT code FROM lobbies")]
    connection.close()
    assert old not in codes and closed not in codes and len(codes) == 1


def test_no_empty_limits_line(device):
    anna = person(device, "Anna")
    code = open_lobby(anna)
    assert "lobby-limits" not in anna.get(f"/lobbies/{code}").text
