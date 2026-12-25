import re

from test_lobbies import members, open_lobby, person


def lobby_with_host(device):
    anna = person(device, "Anna")
    return open_lobby(anna), anna


def test_guest_joins_with_quick_answers(app, device):
    code, anna = lobby_with_host(device)
    phone = device()
    page = phone.get(f"/lobbies/{code}").text
    assert "Join as a guest" in page and f'href="/?next=/lobbies/{code}"' in page
    response = phone.post(
        f"/lobbies/{code}/guest",
        data={"name": "  Gus ", "feel-3": "1", "feel-4": "-1", "feel-6": "2"},
    )
    assert response.url.path == f"/lobbies/{code}"
    assert members(response.text) == ["Anna", "Gus"]
    assert "Join as a guest" not in response.text
    me = phone.get("/me").text
    assert "here as a guest" in me
    assert 'name="trait-3" value="1" checked' in me
    assert 'name="trait-4" value="-1" checked' in me
    assert 'name="trait-6" value="2" checked' in me  # must have (D130)
    assert 'name="no-thanks-3" value="1" checked' not in me
    choose = device().get("/").text
    assert re.search(r"Gus</span> <small>guest</small>", choose)


def test_guest_name_taken_keeps_answers(device):
    code, _ = lobby_with_host(device)
    phone = device()
    response = phone.post(
        f"/lobbies/{code}/guest", data={"name": "anna", "feel-3": "1", "feel-4": "2"}
    )
    assert response.status_code == 422
    assert "This name is taken" in response.text
    assert 'value="anna"' in response.text
    assert re.search(r'name="feel-3" value="1" checked', response.text)
    assert re.search(r'name="feel-4" value="2" checked', response.text)  # must have (D130)
    assert "Must have" in response.text
    assert phone.post(f"/lobbies/{code}/guest", data={"name": " "}).status_code == 422


def test_keep_profile(device):
    code, _ = lobby_with_host(device)
    phone = device()
    phone.post(f"/lobbies/{code}/guest", data={"name": "Gus"})
    assert phone.post("/me/keep").url.query == b"kept=1"
    me = phone.get("/me").text
    assert "here as a guest" not in me
    assert "guest</small>" not in device().get("/").text


def test_the_admin_keeps_a_guest_profile(app, device, admin):
    """D110: for a guest who comes again but didn't keep the profile themselves."""
    from casa_ludica import db  # noqa: PLC0415

    code, anna = lobby_with_host(device)
    device().post(f"/lobbies/{code}/guest", data={"name": "Gus"})
    page = admin.get("/admin/profiles/2").text
    assert "A guest profile is deleted 30 days after it was made" in page
    assert 'value="keep"' not in admin.get("/admin/profiles/1").text  # Anna is no guest
    admin.post("/admin/profiles/2", data={"action": "keep"})
    assert 'value="keep"' not in admin.get("/admin/profiles/2").text
    connection = db.connect(app.state.database)
    with connection:
        connection.execute("UPDATE profiles SET created_at = datetime('now', '-31 days')")
    open_lobby(anna)
    names = [row[0] for row in connection.execute("SELECT name FROM profiles ORDER BY name")]
    connection.close()
    assert names == ["Anna", "Gus"]


def test_old_guests_are_removed(app, device):
    from casa_ludica import db  # noqa: PLC0415

    code, anna = lobby_with_host(device)
    device().post(f"/lobbies/{code}/guest", data={"name": "Old"})
    kept = device()
    kept.post(f"/lobbies/{code}/guest", data={"name": "Kept"})
    kept.post("/me/keep")
    connection = db.connect(app.state.database)
    with connection:
        connection.execute("UPDATE profiles SET created_at = datetime('now', '-31 days')")
    open_lobby(anna)
    names = [row[0] for row in connection.execute("SELECT name FROM profiles ORDER BY name")]
    connection.close()
    assert names == ["Anna", "Kept"]


def test_choosing_a_profile_returns_to_the_lobby(device):
    code, _ = lobby_with_host(device)
    bo = person(device, "Bo")
    bo.post("/leave")
    page = bo.get(f"/?next=/lobbies/{code}").text
    assert f'name="next" value="/lobbies/{code}"' in page
    response = bo.post("/profiles/2/enter", data={"next": f"/lobbies/{code}"})
    assert response.url.path == f"/lobbies/{code}"
    # Only lobby addresses: anything else goes to the start page
    for target in ("https://evil.example/", "//evil.example", "/admin", f"/lobbies/{code}x"):
        bo.post("/leave")
        assert bo.post("/profiles/2/enter", data={"next": target}).url.path == "/"


def test_choosing_a_pin_profile_returns_to_the_lobby(device):
    code, _ = lobby_with_host(device)
    bo = person(device, "Bo")
    bo.post("/me/pin", data={"pin": "1234", "pin_again": "1234"})
    bo.post("/leave")
    page = bo.get(f"/?next=/lobbies/{code}").text
    assert f'href="/profiles/2/enter?next=/lobbies/{code}"' in page or "%2F" in page
    pin_page = bo.get(f"/profiles/2/enter?next=/lobbies/{code}").text
    assert f'name="next" value="/lobbies/{code}"' in pin_page
    response = bo.post("/profiles/2/enter", data={"pin": "1234", "next": f"/lobbies/{code}"})
    assert response.url.path == f"/lobbies/{code}"


def test_qr_code(app, device):
    code, anna = lobby_with_host(device)
    response = anna.get(f"/lobbies/{code}/qr.svg")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert response.text.startswith("<svg")
    assert device().get("/lobbies/ZZZZ/qr.svg").status_code == 404
    assert f'src="/lobbies/{code}/qr.svg"' in anna.get(f"/lobbies/{code}").text


def test_old_guest_hands_over_their_lobby(app, device):
    from casa_ludica import db  # noqa: PLC0415

    guest = device()
    guest.get("/")
    host_code, _ = lobby_with_host(device)
    guest.post(f"/lobbies/{host_code}/guest", data={"name": "Gus"})
    code = open_lobby(guest)  # Gus opens a lobby of his own
    bo = person(device, "Bo")
    bo.post(f"/lobbies/{code}/join")
    connection = db.connect(app.state.database)
    with connection:
        connection.execute(
            "UPDATE profiles SET created_at = datetime('now', '-31 days') WHERE is_guest = 1"
        )
        before = connection.execute(
            "SELECT version FROM lobbies WHERE code = ?", (code,)
        ).fetchone()[0]
    open_lobby(bo)
    row = connection.execute(
        "SELECT host_id, version FROM lobbies WHERE code = ?", (code,)
    ).fetchone()
    connection.close()
    assert row[0] == 3 and row[1] > before  # Bo took over; open pages refresh
    assert members(bo.get(f"/lobbies/{host_code}").text) == ["Anna"]


def test_signed_in_people_stay_themselves(device):
    code, anna = lobby_with_host(device)
    response = anna.post(f"/lobbies/{code}/guest", data={"name": "Zebulon"})
    assert response.url.path == f"/lobbies/{code}"
    assert "Zebulon" not in response.text
    assert "Hello Anna!" in anna.get("/").text
