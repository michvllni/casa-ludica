"""The helper script of the rate-games skill: reading the env file and refusing unsafe setups.

Its calls against a running server are tested in tests/e2e/test_api.py.
"""

import http.server
import importlib.util
import json
import os
import threading
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / ".claude/skills/rate-games/scripts/casa_ludica_api.py"
_spec = importlib.util.spec_from_file_location("casa_ludica_api", SCRIPT)
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)

KEY = "k" * 43


def env_file(tmp_path, text, mode=0o600):
    path = tmp_path / "api.env"
    path.write_text(text)
    path.chmod(mode)
    return path


def test_reads_the_env_file_with_comments_quotes_and_export(tmp_path):
    path = env_file(
        tmp_path,
        f"# Casa Ludica\nexport CASA_LUDICA_URL='https://games.example.org/'\n\n"
        f'CASA_LUDICA_API_KEY="{KEY}"\nOTHER=1\n',
    )
    assert script.settings(path) == ("https://games.example.org", KEY)


@pytest.mark.parametrize(
    "text, problem",
    [
        (f"CASA_LUDICA_API_KEY={KEY}\n", "no CASA_LUDICA_URL"),
        ("CASA_LUDICA_URL=https://games.example.org\n", "no CASA_LUDICA_API_KEY"),
        (f"CASA_LUDICA_URL=http://games.example.org\nCASA_LUDICA_API_KEY={KEY}\n", "https"),
        (f"CASA_LUDICA_URL=games.example.org\nCASA_LUDICA_API_KEY={KEY}\n", "look like"),
        (f"CASA_LUDICA_URL=https://x.org/api\nCASA_LUDICA_API_KEY={KEY}\n", "without a path"),
        ("CASA_LUDICA_URL=https://x.org\nCASA_LUDICA_API_KEY=two words\n", "spaces"),
    ],
)
def test_refuses_incomplete_or_unsafe_settings(tmp_path, text, problem):
    with pytest.raises(script.Problem, match=problem) as caught:
        script.settings(env_file(tmp_path, text))
    assert KEY not in str(caught.value)


def test_plain_http_is_fine_on_this_machine(tmp_path):
    path = env_file(tmp_path, f"CASA_LUDICA_URL=http://127.0.0.1:8000\nCASA_LUDICA_API_KEY={KEY}")
    assert script.settings(path)[0] == "http://127.0.0.1:8000"


def test_a_missing_file_is_named(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("CASA_LUDICA_ENV", raising=False)
    assert script.main(["--env", str(tmp_path / "nope.env"), "check"]) == 1
    assert "No env file at" in capsys.readouterr().err


def test_the_env_file_comes_from_the_option_the_variable_or_the_default(monkeypatch):
    monkeypatch.setenv("CASA_LUDICA_ENV", "/from/variable.env")
    assert script.env_path("/given.env") == Path("/given.env")
    assert script.env_path(None) == Path("/from/variable.env")
    monkeypatch.delenv("CASA_LUDICA_ENV")
    assert script.env_path(None) == Path.home() / ".config/casa-ludica/api.env"


def test_warns_when_others_can_read_the_file(tmp_path, capsys):
    script.warn_if_others_can_read(env_file(tmp_path, "", mode=0o644))
    assert "chmod 600" in capsys.readouterr().err
    script.warn_if_others_can_read(env_file(tmp_path, "", mode=0o600))
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    "path", ["/admin/games", "https://elsewhere.org/api/v1/games", "/api/v1/../admin", "/api/v1//x"]
)
def test_only_api_paths_are_called(path):
    with pytest.raises(script.Problem, match="must start with"):
        script.call("https://games.example.org", KEY, "GET", path)


def test_redirects_are_not_followed():
    # A redirect could send the key to another address
    handler = script._NoRedirects()
    with pytest.raises(script.Problem, match="redirect"):
        handler.redirect_request(None, None, 302, "Found", {}, "https://elsewhere.org/")


def test_the_script_runs_with_python_alone():
    assert os.access(SCRIPT, os.R_OK)
    source = SCRIPT.read_text()
    assert "import fastapi" not in source and "import httpx" not in source


@pytest.mark.parametrize("url", ["https://games.example.org?", "https://games.example.org/#"])
def test_an_address_with_a_query_or_fragment_is_refused(tmp_path, url):
    with pytest.raises(script.Problem, match="without a path"):
        script.settings(env_file(tmp_path, f"CASA_LUDICA_URL={url}\nCASA_LUDICA_API_KEY={KEY}"))


def test_queries_are_encoded_and_only_the_route_is_checked():
    assert script.api_path("/api/v1/bgdb/search?q=Catan Junior") == (
        "/api/v1/bgdb/search?q=Catan+Junior"
    )
    assert script.api_path("/api/v1/bgdb/search?q=Wait...") == "/api/v1/bgdb/search?q=Wait..."
    assert script.api_path("/api/v1/bgdb/search?q=a&b") == "/api/v1/bgdb/search?q=a&b="
    with pytest.raises(script.Problem):
        script.api_path("/api/v1/games 7")


class _Site(http.server.BaseHTTPRequestHandler):
    """Answers like a misconfigured site would."""

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/api/v1/moved"):
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:9/elsewhere")
            self.end_headers()
            return
        body = b"<html>Log in</html>" if "html" in self.path else b'{"ok": true}'
        if self.path.startswith("/api/v1/echo"):
            body = json.dumps({"path": self.path}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_DELETE(self):  # noqa: N802
        sent = self.headers.get("Content-Length")
        body = json.dumps({"deleted": self.path, "length": sent}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def site(monkeypatch):
    # A proxy that doesn't exist: the key must not go there for this machine
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.setenv("no_proxy", "")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_calls_skip_the_proxy_for_this_machine(site):
    assert script.call(site, KEY, "GET", "/api/v1/levels") == {"ok": True}


def test_a_real_redirect_is_refused(site):
    with pytest.raises(script.Problem, match="redirect"):
        script.call(site, KEY, "GET", "/api/v1/moved")


def test_an_answer_that_isnt_json_is_explained(site):
    with pytest.raises(script.Problem, match="isn't JSON"):
        script.call(site, KEY, "GET", "/api/v1/html")


def test_a_query_with_spaces_arrives_encoded(site):
    answer = script.call(site, KEY, "GET", "/api/v1/echo?q=Catan Junior")
    assert answer == {"path": "/api/v1/echo?q=Catan+Junior"}


def test_delete_sends_no_body(site, tmp_path, monkeypatch, capsys):
    env = env_file(tmp_path, f"CASA_LUDICA_URL={site}\nCASA_LUDICA_API_KEY={KEY}\n")
    assert script.main(["--env", str(env), "delete", "/api/v1/games/3/bgg"]) == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer == {"deleted": "/api/v1/games/3/bgg", "length": None}
