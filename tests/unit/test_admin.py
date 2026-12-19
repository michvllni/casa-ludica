import logging

import pytest
from fastapi.testclient import TestClient

from casa_ludica import api_tokens, db
from casa_ludica.app import create_app


def is_admin(client):
    return "Log out" in client.get("/admin").text


def test_login_and_logout(device, admin_password):
    phone = device()
    assert phone.post("/admin/login", data={"password": "wrong"}).status_code == 403
    assert not is_admin(phone)
    phone.post("/admin/login", data={"password": admin_password})
    assert is_admin(phone)
    assert not is_admin(device())
    phone.post("/admin/logout")
    assert not is_admin(phone)


def test_password_guessing_is_limited(device, admin_password):
    for _ in range(5):
        assert device().post("/admin/login", data={"password": "x"}).status_code == 403
    assert device().post("/admin/login", data={"password": admin_password}).status_code == 429


def test_a_guest_cannot_lock_out_the_admin(app, admin_password):
    guest = TestClient(app, client=("10.0.0.1", 1))
    owner = TestClient(app, client=("10.0.0.2", 1), headers={"accept-language": "en"})
    for _ in range(60):
        guest.post("/admin/login", data={"password": "x"})
    owner.post("/admin/login", data={"password": admin_password})
    assert is_admin(owner)


def test_guessing_from_many_addresses_is_limited(app, admin_password):
    for number in range(50):
        phone = TestClient(app, client=(f"10.0.1.{number}", 1))
        assert phone.post("/admin/login", data={"password": "x"}).status_code == 403
    phone = TestClient(app, client=("10.0.2.1", 1))
    assert phone.post("/admin/login", data={"password": admin_password}).status_code == 429


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/admin/games/new"),
        ("GET", "/admin/games/new/cover"),
        ("POST", "/admin/games"),
        ("GET", "/admin/games/1"),
        ("POST", "/admin/games/1"),
        ("GET", "/admin/games/1/delete"),
        ("POST", "/admin/games/1/delete"),
        ("POST", "/admin/games/1/lend"),
        ("POST", "/admin/games/1/return"),
        ("GET", "/admin/profiles"),
        ("GET", "/admin/profiles/1"),
        ("POST", "/admin/profiles/1"),
        ("GET", "/admin/password"),
        ("POST", "/admin/password"),
        ("GET", "/admin/tokens"),
        ("POST", "/admin/tokens/1"),
        ("POST", "/admin/api-access"),
        ("POST", "/admin/api-access/revoke"),
    ],
)
def test_admin_pages_need_a_login(device, method, path):
    phone = device()
    phone.follow_redirects = False
    response = phone.request(method, path)
    assert (response.status_code, response.headers["location"]) == (303, "/admin")


def test_every_admin_route_is_covered_by_the_login_test(app):
    protected = test_admin_pages_need_a_login.pytestmark[0].args[1]
    tested = {(method, path.replace("1", "*")) for method, path in protected}
    open_paths = {"/admin", "/admin/login", "/admin/logout", "/admin/setup"}
    from casa_ludica import admin

    routes = {
        (method, "/".join("*" if part.startswith("{") else part for part in route.path.split("/")))
        for router in (admin.router, admin.public)
        for route in router.routes
        for method in route.methods
    }
    unprotected = {(method, path) for method, path in routes if path in open_paths}
    # GET /admin/games only redirects to the public list
    assert routes - unprotected - tested == {("GET", "/admin/games")}


def test_old_admin_session_expires(app, admin):
    connection = db.connect(app.state.database)
    connection.execute("UPDATE admin_sessions SET created_at = datetime('now', '-8 days')")
    connection.commit()
    connection.close()
    assert not is_admin(admin)


def test_changing_the_configured_password_ends_sessions(tmp_path, admin, monkeypatch):
    token = admin.cookies["admin"]
    monkeypatch.setenv("CASA_LUDICA_ADMIN_PASSWORD", "another password")
    later = TestClient(create_app(tmp_path), cookies={"admin": token})
    assert "Log out" not in later.get("/admin").text


def test_password_file_is_used(tmp_path, monkeypatch):
    secret = tmp_path / "secret"
    secret.write_text("from the file\n")
    monkeypatch.setenv("CASA_LUDICA_ADMIN_PASSWORD_FILE", str(secret))
    phone = TestClient(create_app(tmp_path), headers={"accept-language": "en"})
    phone.post("/admin/login", data={"password": "from the file"})
    assert is_admin(phone)
    secret.write_text("\n")
    with pytest.raises(ValueError, match="is empty"):
        create_app(tmp_path)


@pytest.fixture
def unconfigured(tmp_path, monkeypatch, caplog):
    monkeypatch.delenv("CASA_LUDICA_ADMIN_PASSWORD")
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        app = create_app(tmp_path)
    assert app.state.setup_code in caplog.text
    return app


def test_first_start_asks_for_a_password(unconfigured, tmp_path, caplog):
    phone = TestClient(unconfigured, headers={"accept-language": "en"})
    code = unconfigured.state.setup_code
    assert "Set up the admin area" in phone.get("/admin").text
    data = {"code": "nope", "password": "long enough"}
    assert phone.post("/admin/setup", data=data).status_code == 403
    assert phone.post("/admin/setup", data={"code": code, "password": "short"}).status_code == 422
    assert not is_admin(phone)
    phone.post("/admin/setup", data={"code": code, "password": "long enough"})
    assert is_admin(phone)

    # The setup can't be repeated, not even with the right code
    other = TestClient(unconfigured, headers={"accept-language": "en"})
    other.post("/admin/setup", data={"code": code, "password": "taking over"})
    assert not is_admin(other)
    other.post("/admin/login", data={"password": "long enough"})
    assert is_admin(other)

    # After a restart the password is still there and no new code is announced
    caplog.clear()
    restarted = create_app(tmp_path)
    assert "setup code" not in caplog.text
    cookies = {"admin": phone.cookies["admin"]}
    assert (
        "Log out"
        in TestClient(restarted, cookies=cookies, headers={"accept-language": "en"})
        .get("/admin")
        .text
    )


def test_setup_code_guessing_is_limited(unconfigured):
    phone = TestClient(unconfigured)
    for _ in range(5):
        phone.post("/admin/setup", data={"code": "x", "password": "long enough"})
    data = {"code": unconfigured.state.setup_code, "password": "long enough"}
    assert phone.post("/admin/setup", data=data).status_code == 429


def test_changing_the_stored_password_signs_out_other_devices(unconfigured):
    phone, other = (TestClient(unconfigured, headers={"accept-language": "en"}) for _ in "ab")
    data = {"code": unconfigured.state.setup_code, "password": "long enough"}
    phone.post("/admin/setup", data=data)
    other.post("/admin/login", data={"password": "long enough"})
    assert is_admin(other)
    phone.post("/admin/password", data={"password": "something new"})
    assert is_admin(phone)
    assert not is_admin(other)
    assert other.post("/admin/login", data={"password": "long enough"}).status_code == 403


def test_configured_password_wins_over_the_stored_one(unconfigured, tmp_path, monkeypatch):
    data = {"code": unconfigured.state.setup_code, "password": "stored one"}
    TestClient(unconfigured).post("/admin/setup", data=data)
    monkeypatch.setenv("CASA_LUDICA_ADMIN_PASSWORD", "from outside")
    phone = TestClient(create_app(tmp_path), headers={"accept-language": "en"})
    assert phone.post("/admin/login", data={"password": "stored one"}).status_code == 403
    phone.post("/admin/login", data={"password": "from outside"})
    assert is_admin(phone)
    assert "Change password" not in phone.get("/admin").text
    assert phone.get("/admin/password").url.path == "/admin"


def test_admin_removes_a_pin_and_deletes_a_profile(device, admin):
    owner = device()
    owner.post("/profiles", data={"name": "Bo", "pin": "4711"})
    for _ in range(5):
        device().post("/profiles/1/enter", data={"pin": "0000"})
    admin.post("/admin/profiles/1", data={"action": "remove_pin"})
    phone = device()
    phone.post("/profiles/1/enter")
    assert "Hello Bo!" in phone.get("/").text

    admin.post("/admin/profiles/1", data={"action": "delete"})
    assert "Who are you?" in owner.get("/").text
    assert "No profiles yet." in admin.get("/admin/profiles").text


# --- API tokens (D82); the login test above covers their routes -----------------------------


@pytest.fixture
def store(app):
    database = db.connect(app.state.database)
    yield database
    database.close()


def test_api_keys_saved_in_the_admin_area_win_over_the_server(app, admin, store):
    app.state.server_tokens["bgdb"] = "from-the-server"
    api_tokens.apply(app, store)
    assert app.state.bgdb.token == "from-the-server"
    assert not app.state.bgg.enabled
    page = admin.get("/admin/tokens").text
    assert page.count("In use: From the server settings") == 1
    assert page.count("In use: None") == 2  # BGG and GameUPC
    assert "from-the-server" not in page

    app.state.bgdb.lookups_left = 3
    answer = admin.post("/admin/tokens/bgdb", data={"token": "  saved-here-123  "})
    assert "Key saved." in answer.text
    assert app.state.bgdb.token == "saved-here-123"
    assert app.state.bgdb.lookups_left is None  # new key, new limits
    admin.post("/admin/tokens/bgg", data={"token": "bgg-key-4567"})
    assert app.state.bgg.enabled and app.state.bgg.token == "bgg-key-4567"
    page = admin.get("/admin/tokens?saved=saved").text
    assert "Key saved." in page
    assert page.count("In use: Saved here") == 2
    assert "saved-here-123" not in page and "bgg-key-4567" not in page

    admin.post("/admin/tokens/bgdb", data={"action": "remove"})
    admin.post("/admin/tokens/bgg", data={"action": "remove"})
    assert app.state.bgdb.token == "from-the-server"
    assert not app.state.bgg.enabled
    assert api_tokens.saved(store) == {}


def test_a_saved_api_key_is_used_after_a_restart(app, admin, tmp_path):
    admin.post("/admin/tokens/bgg", data={"token": "bgg-key-4567"})
    assert create_app(tmp_path).state.bgg.token == "bgg-key-4567"


def test_unusable_api_keys_are_refused(app, admin, store):
    for token in ("short", "with space inside", "ümlaut-key-123", "x" * 501, ""):
        answer = admin.post("/admin/tokens/bgg", data={"token": token})
        assert answer.status_code == 422, token
        assert "A key has 8 to 500 characters" in answer.text
    assert admin.post("/admin/tokens/other", data={"token": "abcdefgh1"}).status_code == 404
    assert api_tokens.saved(store) == {} and not app.state.bgg.enabled


def test_a_refused_key_is_not_shown_and_other_sites_cant_set_keys(app, admin):
    answer = admin.post("/admin/tokens/bgg", data={"token": "has space-secret"})
    assert answer.status_code == 422 and "has space-secret" not in answer.text
    answer = admin.post(
        "/admin/tokens/bgg",
        data={"token": "bgg-key-4567"},
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert answer.status_code == 403 and not app.state.bgg.enabled


def test_a_new_key_ends_the_old_keys_limits(app):
    from casa_ludica import bgdb, bgg

    old = bgdb.Client("https://bgdb.test/v1", token="old-key-1234")
    old._blocked_until = old.clock() + 999  # noqa: SLF001
    old.lookups_left = 0
    generation = old._generation  # noqa: SLF001
    old.use_token("new-key-1234")
    assert old.lookups_left is None and old._blocked_until == 0  # noqa: SLF001
    # A late answer to a request made with the old key changes nothing
    old._note_limits(  # noqa: SLF001
        {"x-ratelimit-weekly-detail-remaining": "0", "x-ratelimit-weekly-detail-limit": "50"},
        generation,
    )
    assert old.lookups_left is None
    geek = bgg.Client(token="old-key-1234")
    geek._blocked_until = geek.clock() + 999  # noqa: SLF001
    geek.use_token("new-key-1234")
    assert geek._blocked_until == 0  # noqa: SLF001


def test_removed_keys_dont_linger_in_the_file(app, admin):
    admin.post("/admin/tokens/bgg", data={"token": "linger-check-key-9876"})
    admin.post("/admin/tokens/bgg", data={"action": "remove"})
    for file in app.state.database.parent.glob(app.state.database.name + "*"):
        assert b"linger-check-key-9876" not in file.read_bytes(), file
    # Nothing saved: no "removed" message
    page = admin.post("/admin/tokens/bgg", data={"action": "remove"}).text
    assert "Saved key removed" not in page
