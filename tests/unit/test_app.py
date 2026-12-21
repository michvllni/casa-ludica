from fastapi.testclient import TestClient

from casa_ludica.app import create_app


def test_healthz_reports_schema(tmp_path):
    response = TestClient(create_app(tmp_path)).get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["schema"] >= 1


def test_healthz_fails_when_the_database_is_gone(tmp_path):
    client = TestClient(create_app(tmp_path))
    for file in tmp_path.glob("casa-ludica.db*"):
        file.unlink()

    assert client.get("/healthz").status_code == 503
    assert not (tmp_path / "casa-ludica.db").exists()


def test_unknown_page_is_404(tmp_path):
    assert TestClient(create_app(tmp_path)).get("/nope").status_code == 404


def test_menu_links_home_profile_lobbies_games_and_admin(device):
    page = device().get("/games").text
    menu = page.split('<details class="menu">')[1].split("</details>")[0]
    assert '<a href="/">Home</a>' in menu
    for href in ("/me", "/lobbies", "/games", "/admin"):
        assert f'href="{href}"' in menu
    # The page you are on is marked; the footer keeps only the credits (D125)
    assert '<a href="/games" aria-current="page">Games</a>' in menu
    assert 'href="/me"' not in page.split("<footer")[1]


def test_no_other_site_frames_the_pages_or_learns_their_addresses(device):
    """D109: against tricking a click on "fill into mine" from inside a frame."""
    for path in ("/", "/welcome", "/admin/login", "/healthz", "/static/welcome.js"):
        headers = device().get(path).headers
        assert headers["content-security-policy"] == "frame-ancestors 'none'"
        assert headers["x-frame-options"] == "DENY"
        assert headers["referrer-policy"] == "same-origin"
        assert headers["x-content-type-options"] == "nosniff"
