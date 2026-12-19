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


def test_footer_links_to_profile_lobbies_games_and_admin(device):
    footer = device().get("/games").text.split("<footer")[1]
    for href in ("/me", "/lobbies", "/games", "/admin"):
        assert f'href="{href}"' in footer
