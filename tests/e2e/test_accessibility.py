"""Every main page passes axe-core's WCAG 2.2 A and AA rules without serious findings (D122).

The lobby's voting states are checked in test_lobby.py, the suggestions in test_suggest.py and
the guest page in test_guest_page.py, where those pages are reached anyway.
"""

import re

from playwright.sync_api import Page, expect
from test_catalog import log_in


def add_game(page: Page, title: str):
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill(title)
    page.get_by_label("Players, at least").fill("2")
    page.get_by_label("Players, at most").fill("4")
    page.get_by_label("Minutes, at least").fill("20")
    page.get_by_label("Minutes, at most").fill("40")
    page.get_by_label("Dice Rolling", exact=True).check()
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name=title)).to_be_visible()


def visit(page: Page, path: str):
    page.goto(path)
    page.check_accessibility()


def test_visitor_pages(page: Page, unique):
    log_in(page)
    add_game(page, unique)
    game_page = page.url
    page.context.clear_cookies()
    for path in ["/", "/games", game_page, "/profiles", "/profiles/new", "/welcome", "/admin"]:
        visit(page, path)


def test_player_pages(page: Page, unique):
    page.goto("/profiles/new")
    page.get_by_label("Name").fill(unique)
    page.get_by_role("button", name="Create profile").click()
    expect(page.get_by_role("heading", name="My preferences")).to_be_visible()
    page.check_accessibility()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("status")).to_have_text("Saved.")
    page.check_accessibility()  # with the status message shown
    for path in ["/me/pin", "/me/plays", "/suggest", "/lobbies"]:
        visit(page, path)
    page.goto("/me/pin")
    page.get_by_label("New PIN").fill("2468")
    page.get_by_role("button", name="Save PIN").click()
    expect(page.get_by_role("status")).to_be_visible()
    page.context.clear_cookies()  # back to choosing a profile
    page.goto("/")
    page.locator('a[href*="/enter"]', has_text=unique).click()
    expect(page.get_by_label("PIN")).to_be_visible()
    page.check_accessibility()  # asks for the PIN
    page.get_by_label("PIN").fill("2468")
    page.get_by_role("button", name="Continue").click()
    expect(page.get_by_role("link", name="What shall we play?")).to_be_visible()
    page.goto("/suggest")
    page.get_by_label("Players").fill("2")
    page.get_by_role("button", name="Show suggestions").click()
    page.check_accessibility()
    page.goto("/lobbies")
    page.get_by_role("button", name="Open a lobby").click()
    expect(page).to_have_url(re.compile(r"/lobbies/[A-Z]{4}$"))
    page.check_accessibility()
    visit(page, page.url + "/games")
    response = page.goto("/lobbies/QQQQ")  # no such lobby
    assert response.status == 404
    page.check_accessibility()


def test_admin_pages(page: Page, unique):
    log_in(page)
    add_game(page, unique)
    game_id = page.url.rstrip("/").rsplit("/", 1)[1]
    paths = [
        "/admin",
        "/admin/games/find",
        "/admin/games/new",
        f"/admin/games/{game_id}",
        f"/admin/games/{game_id}/delete",
        "/admin/barcodes",
        "/admin/traits",
        "/admin/traits/new",
        "/admin/tags",
        "/admin/locations",
        "/admin/profiles",
        "/admin/tokens",
        "/admin/password",
        f"/admin/games/{game_id}/bgg",
    ]
    for path in paths:
        visit(page, path)

    page.goto("/admin/locations")
    page.get_by_label("New location").fill(unique)
    page.get_by_role("button", name="Add").click()
    expect(page.get_by_role("status")).to_be_visible()
    page.check_accessibility()
    page.goto("/admin/traits")
    trait = page.locator('a[href^="/admin/traits/"]:not([href*="new"])').first.get_attribute("href")
    page.goto("/admin/tags")
    tag = page.locator('a[href^="/admin/tags/"][href$="/delete"]').first.get_attribute("href")
    page.goto("/admin/profiles")
    profile = page.locator('a[href^="/admin/profiles/"]').first.get_attribute("href")
    page.goto("/admin/locations")
    location = page.locator('a[href^="/admin/locations/"][href$="/delete"]').first.get_attribute(
        "href"
    )
    for path in [trait, trait + "/delete", tag, profile, location]:
        visit(page, path)
