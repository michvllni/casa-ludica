import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, expect
from test_catalog import log_in

GAME_FIELDS = {"min_players": 2, "max_players": 4, "min_minutes": 30, "max_minutes": 30}
COPIED = """
window.__copied = [];
Object.defineProperty(navigator, "clipboard", {
  configurable: true,
  value: { writeText: async (text) => { window.__copied.push(text); } },
});
"""


def create_key(page: Page) -> str:
    """A new key from the API keys page; rotating an existing one asks first."""
    page.goto("/admin/tokens")
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name=re.compile(r"^(Create a key|Rotate the key)$")).click()
    return page.locator("code.api-key").inner_text()


def test_admin_creates_an_api_key_that_feeds_a_game(page: Page, unique):
    log_in(page)
    page.get_by_role("link", name="API keys").click()
    # BGG and GameUPC, in tests
    expect(page.get_by_text("In use: From the server settings")).to_have_count(2)
    page.check_width()
    key = create_key(page)
    assert len(key) > 30
    page.check_width()

    headers = {"Authorization": f"Bearer {key}"}
    game = page.request.post(
        "/api/v1/games",
        headers=headers,
        data={
            "title": unique,
            "min_players": 2,
            "max_players": 4,
            "min_minutes": 30,
            "max_minutes": 30,
            "min_age": 10,
            "levels": {"planning": 3.5, "luck": 3, "communication": 1, "creativity": 0.5},
        },
    )
    assert game.status == 201, game.text()
    assert page.request.get("/api/v1/games", headers={"Authorization": "Bearer x"}).status == 401

    # The admin form shows what the API saved
    page.goto(f"/admin/games/{game.json()['id']}")
    expect(page.get_by_label(re.compile("^Communication"))).to_have_value(re.compile(r"^1(\.0)?$"))
    expect(page.get_by_label(re.compile("^Planning"))).to_have_value("3.5")
    page.check_width()


SCRIPT = Path(__file__).parents[2] / ".claude/skills/rate-games/scripts/casa_ludica_api.py"


def test_the_rate_games_skill_script_feeds_a_game(page: Page, base_url, unique, tmp_path):
    """The skill's helper script, with the key from an env file, against the real server."""
    log_in(page)
    key = create_key(page)
    env = tmp_path / "api.env"
    env.write_text(f"CASA_LUDICA_URL={base_url}\nCASA_LUDICA_API_KEY={key}\n")
    env.chmod(0o600)

    def run(*args, body=None):
        result = subprocess.run(  # noqa: S603
            [sys.executable, str(SCRIPT), "--env", str(env), *args],
            input=None if body is None else json.dumps(body),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert key not in result.stdout + result.stderr
        return result

    check = run("check")
    assert check.returncode == 0 and check.stdout.startswith(f"OK: {base_url} accepts the key")
    game = json.loads(
        run(
            "post",
            "/api/v1/games",
            body={**GAME_FIELDS, "title": unique, "tags": ["Dice Rolling", "Card Game"]},
        ).stdout
    )
    rated = json.loads(
        run(
            "patch", f"/api/v1/games/{game['id']}", body={"levels": {"luck": 4, "fast": 4.5}}
        ).stdout
    )
    assert rated["levels"] == {"luck": 4.0, "fast": 4.5}
    listed = json.loads(run("games").stdout)
    mine = next(entry for entry in listed if entry["id"] == game["id"])
    assert mine["levels"] == {"luck": 4.0, "fast": 4.5} and "description_de" not in mine
    found = json.loads(run("get", f"/api/v1/bgdb/search?q={unique}").stdout)
    assert len(found) == 1 and unique in found[0]["name"]  # the fake names it after the search
    tagged = json.loads(
        run("tags", str(game["id"]), "--add", "Take That", "--remove", "card game").stdout
    )
    assert tagged["tags"] == ["Dice Rolling", "Take That"]

    # A box photo up, the stored cover back down (D112)
    box = tmp_path / "box.png"
    Image.new("RGB", (400, 300), "teal").save(box)
    uploaded = run("cover", str(game["id"]), "--upload", str(box))
    assert uploaded.returncode == 0, uploaded.stderr
    assert json.loads(uploaded.stdout)["id"] == game["id"]
    saved = tmp_path / "cover.jpg"
    assert run("cover", str(game["id"]), "--save", str(saved)).returncode == 0
    with Image.open(saved) as cover:
        assert cover.format == "JPEG" and cover.size == (400, 300)
    again = run("cover", str(game["id"]), "--save", str(saved))
    assert again.returncode == 1 and "exists already" in again.stderr
    assert (
        "404"
        in run(
            "cover", str(game["id"]), "--save", str(tmp_path / "b.jpg"), "--source", "bgg"
        ).stderr
    )

    refused = run("patch", f"/api/v1/games/{game['id']}", body={"levels": {"luck": 7}})
    assert refused.returncode == 1 and "422" in refused.stderr
    env.write_text(f"CASA_LUDICA_URL={base_url}\nCASA_LUDICA_API_KEY=wrong-key-1234\n")
    assert "401" in run("check").stderr


def test_the_key_can_be_copied_and_rotated(page: Page, base_url):
    log_in(page)
    page.add_init_script(COPIED)
    first = create_key(page)
    page.get_by_role("button", name="Copy the key").click()
    expect(page.get_by_role("button", name="Copied")).to_be_visible()
    page.get_by_role("button", name="Copy as env file (address and key)").click()
    copied = page.evaluate("window.__copied")
    assert copied == [first, f"CASA_LUDICA_URL={base_url}\nCASA_LUDICA_API_KEY={first}\n"]
    expect(page.get_by_role("button", name="Copy the key")).to_be_visible()  # label is back
    page.check_width()

    # Saying no to the question keeps the key
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.get_by_role("button", name="Rotate the key").click()
    expect(page.locator("code.api-key")).to_have_text(first)

    second = create_key(page)
    assert second != first
    expect(page.get_by_text("Key rotated: the old one no longer works.")).to_be_visible()

    def status(key):
        return page.request.get("/api/v1/levels", headers={"Authorization": f"Bearer {key}"}).status

    assert (status(first), status(second)) == (401, 200)


def test_without_a_clipboard_the_key_is_selected_for_copying(page: Page):
    log_in(page)
    page.add_init_script(
        'Object.defineProperty(navigator, "clipboard", {configurable: true, value: undefined});'
    )
    create_key(page)
    page.get_by_role("button", name="Copy as env file (address and key)").click()
    expect(page.get_by_text("Copying didn't work")).to_be_visible()
    expect(page.locator("pre.api-key-env")).to_be_visible()
    assert "CASA_LUDICA_API_KEY=" in page.evaluate("String(window.getSelection())")


def test_the_game_list_shows_level_bars(page: Page, unique, screen):
    """Each game's levels as six small bars, readable in light and dark mode (D95)."""
    log_in(page)
    headers = {"Authorization": f"Bearer {create_key(page)}"}
    levels = {"complexity": 2, "luck": 4.5, "planning": 1, "fast": 5, "communication": 3}
    game = page.request.post(
        "/api/v1/games",
        headers=headers,
        data={"title": unique, **GAME_FIELDS, "levels": levels},
    )
    assert game.ok
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        page.goto(f"/games?q={unique}")
        bars = page.locator(".level-bars")
        expect(bars).to_have_count(1)
        expect(bars).to_have_attribute("aria-label", re.compile(r"^Luck: 4\.5 out of 5, "))
        expect(page.locator(".level-bar.unrated")).to_have_count(1)  # creativity
        box = bars.bounding_box()
        assert box and box["width"] > 20 and box["height"] > 20
        page.check_width()
        page.screenshot(path=f"test-results/level-bars-{screen.replace(' ', '-')}-{scheme}.png")
