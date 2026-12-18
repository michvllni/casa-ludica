"""The helper script of the rate-games skill: reading the env file and refusing unsafe setups.

Its calls against a running server are tested in tests/e2e/test_api.py.
"""

import importlib.util
import os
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
