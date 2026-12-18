import random

from playwright.sync_api import Page, expect
from test_catalog import log_in


def new_barcode():
    """A made-up EAN-13 with a correct check digit, different for every test."""
    digits = [4, 0, 0, 6, *(random.randrange(10) for _ in range(8))]  # noqa: S311
    total = sum(d * (3 if i % 2 else 1) for i, d in enumerate(digits))
    return "".join(map(str, digits)) + str((10 - total % 10) % 10)


def test_admin_adds_a_game_by_barcode_and_title(page: Page, unique):
    barcode = new_barcode()
    log_in(page)
    page.get_by_role("link", name="Add game").click()
    page.get_by_role("textbox", name="Barcode (EAN)").fill(barcode)
    page.get_by_role("button", name="Look up").first.click()
    expect(page.get_by_text("BGDB doesn't know this barcode yet")).to_be_visible()
    page.check_width()

    page.get_by_role("searchbox", name="Title").fill(unique)
    page.get_by_role("button", name="Look up").last.click()
    expect(page.get_by_text(f"{unique} – Sonderausgabe")).to_be_visible()
    expect(page.get_by_text(f"Barcode {barcode} is saved with the game.")).to_be_visible()
    expect(page.get_by_text("249 of 250 BGDB game lookups left this week.")).to_be_visible()
    page.check_width()
    page.get_by_role("link", name=f"Add: {unique} – Sonderausgabe").click()

    expect(page.get_by_text("Filled in from BGDB.")).to_be_visible()
    expect(page.get_by_label("Title")).to_have_value(unique)
    expect(page.get_by_label("Players, at most")).to_have_value("4")
    expect(page.get_by_label("German description")).to_have_value("Ein erfundenes Spiel für Tests.")
    expect(page.get_by_role("slider", name="Complexity")).to_have_attribute("aria-valuetext", "3")
    expect(page.get_by_label("Dice Rolling")).to_be_checked()
    page.check_width()
    page.get_by_role("button", name="Save").click()

    expect(page.get_by_role("heading", name=unique)).to_be_visible()
    expect(page.locator(".tags li")).to_have_text(["Dice Rolling", "Fantasy"])
    credit = page.get_by_role("link", name="Data from theboardgamedb.com")
    expect(credit).to_have_attribute("href", f"https://theboardgamedb.com/games/e2e-{unique}")

    # The barcode is now known here, so the next scan finds the game at once
    page.goto("/admin/games/find")
    page.get_by_role("textbox", name="Barcode (EAN)").fill(barcode)
    page.get_by_role("button", name="Look up").first.click()
    expect(page.get_by_text("This barcode belongs to")).to_be_visible()
    page.get_by_role("link", name=unique).click()
    expect(page.get_by_role("heading", name=unique)).to_be_visible()


def test_a_found_game_already_in_the_collection_is_marked(page: Page, unique):
    log_in(page)
    page.goto(f"/admin/games/find?q={unique}")
    page.get_by_role("link", name=f"Add: {unique} – Sonderausgabe").click()
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name=unique)).to_be_visible()
    page.goto(f"/admin/games/find?q={unique}")
    expect(page.get_by_role("link", name="Already in the collection")).to_be_visible()


def test_admin_photographs_a_barcode(page: Page):
    from barcode_photo import barcode_photo

    barcode = new_barcode()
    log_in(page)
    page.goto("/admin/games/find")
    expect(page.get_by_role("button", name="Read the photo")).to_be_hidden()
    page.check_width()
    # Choosing the photo sends it at once; on a phone the camera opens instead
    page.get_by_label("Photograph the barcode").set_input_files(
        {"name": "barcode.jpg", "mimeType": "image/jpeg", "buffer": barcode_photo(barcode)}
    )
    expect(page.get_by_text("BGDB doesn't know this barcode yet")).to_be_visible()
    expect(page.get_by_label("Barcode (EAN)")).to_have_value(barcode)


def test_a_photo_without_a_barcode_is_explained(page: Page):
    from barcode_photo import plain_photo

    log_in(page)
    page.goto("/admin/games/find")
    page.get_by_label("Photograph the barcode").set_input_files(
        {"name": "box.jpg", "mimeType": "image/jpeg", "buffer": plain_photo()}
    )
    problem = page.get_by_role("alert")
    expect(problem).to_contain_text("No barcode could be read in the photo")
    expect(problem).to_be_focused()
    expect(page).to_have_title("Add a game – Casa Ludica")
