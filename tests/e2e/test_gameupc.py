import re
import time
import urllib.parse

from fake_gameupc import VOTES, suggested_id, suggested_name
from playwright.sync_api import Page, expect
from test_catalog import log_in


def made_up_ean(unique):
    """An in-store EAN-13 (starting with 2) with a correct check digit, new for each test."""
    body = "2" + str(int(unique[1:], 16) % 10**11).zfill(11)
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(body))
    return body + str((10 - total % 10) % 10)


def test_a_barcode_found_by_gameupc_becomes_a_game(page: Page, unique):
    ean = made_up_ean(unique)
    name = suggested_name(ean)
    log_in(page)
    page.goto("/admin/games/find")
    page.get_by_label("Barcode (EAN)").fill(ean)
    page.get_by_label("Barcode (EAN)").press("Enter")
    expect(page.get_by_role("heading", name="Suggestions from GameUPC")).to_be_visible()
    expect(page.get_by_text("80% sure")).to_be_visible()
    expect(page.get_by_text("Barcodes powered by")).to_be_visible()
    page.check_width()

    page.get_by_role("link", name=f"This one: {name}").click()
    expect(page.get_by_text(f"Chosen: {name}.")).to_be_visible()
    page.check_width()
    # The fake BGDB knows a game by that name, so its details can be used
    page.get_by_role("link", name=re.compile(rf"^Add: {name}")).click()
    expect(page).to_have_url(re.compile(rf"bgg={suggested_id(ean)}"))
    expect(
        page.get_by_text("After saving, the game is linked to this BoardGameGeek game")
    ).to_be_visible()
    page.get_by_role("button", name="Save").click()
    expect(page).to_have_url(re.compile(r"/games/\d+$"))
    game_page = page.url

    # The choice went to GameUPC as a vote, and the barcode now leads to the game
    # (sent after the page is answered, so it may take a moment)
    deadline = time.monotonic() + 5
    while not any(vote[:2] == (ean, suggested_id(ean)) for vote in VOTES):
        assert time.monotonic() < deadline, VOTES
        time.sleep(0.1)
    page.goto("/admin/games/find")
    page.get_by_label("Barcode (EAN)").fill(ean)
    page.get_by_label("Barcode (EAN)").press("Enter")
    expect(page.get_by_role("link", name=re.compile(name)).first).to_have_attribute(
        "href", urllib.parse.urlsplit(game_page).path
    )


def test_the_keys_page_explains_where_keys_come_from(page: Page):
    log_in(page)
    page.goto("/admin/tokens")
    # Collapsed until asked for
    hint = page.get_by_text("The address is at the very bottom of gameupc.com")
    expect(hint).to_be_hidden()
    page.get_by_text("What for, and how to get one?").first.click()
    expect(hint).to_be_visible()
    expect(page.get_by_role("link", name="boardgamegeek.com/applications")).to_be_hidden()
    page.check_width()
