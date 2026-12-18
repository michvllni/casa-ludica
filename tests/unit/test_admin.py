import logging

import pytest
from fastapi.testclient import TestClient

from casa_ludica import db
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
        ("POST", "/admin/games"),
        ("GET", "/admin/games/1"),
        ("POST", "/admin/games/1"),
        ("GET", "/admin/games/1/delete"),
        ("POST", "/admin/games/1/delete"),
        ("GET", "/admin/profiles"),
        ("GET", "/admin/profiles/1"),
        ("POST", "/admin/profiles/1"),
        ("GET", "/admin/password"),
        ("POST", "/admin/password"),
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
