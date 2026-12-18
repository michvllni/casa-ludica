import pytest
from fastapi.testclient import TestClient

from casa_ludica.app import create_app

PASSWORD = "correct horse"


@pytest.fixture(autouse=True)
def admin_password(monkeypatch):
    """Tests that need another setup change the environment before creating the app."""
    monkeypatch.setenv("CASA_LUDICA_ADMIN_PASSWORD", PASSWORD)
    monkeypatch.delenv("CASA_LUDICA_ADMIN_PASSWORD_FILE", raising=False)
    return PASSWORD


@pytest.fixture
def app(tmp_path):
    return create_app(tmp_path)


@pytest.fixture
def device(app):
    """Creates separate devices (cookie jars) that talk to the same app."""
    return lambda: TestClient(app, headers={"accept-language": "en"})


@pytest.fixture
def admin(device, admin_password):
    client = device()
    client.post("/admin/login", data={"password": admin_password})
    return client
