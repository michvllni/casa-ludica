import re

from playwright.sync_api import Page, expect
from test_catalog import log_in


def test_admin_creates_an_api_key_that_feeds_a_game(page: Page, unique):
    log_in(page)
    page.get_by_role("link", name="API keys").click()
    expect(page.get_by_text("In use: From the server settings")).to_have_count(1)  # BGG, in tests
    page.check_width()
    page.get_by_role("button", name=re.compile(r"Create (a|a new) key")).click()
    key = page.locator("code.api-key").inner_text()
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
