import io

from PIL import Image
from playwright.sync_api import Page, expect


def log_in(page: Page):
    page.goto("/")
    page.get_by_role("link", name="Admin").click()
    page.get_by_label("Password").fill("test-password")
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_role("button", name="Log out")).to_be_visible()


def photo():
    data = io.BytesIO()
    Image.new("RGB", (900, 600), "teal").save(data, "JPEG")
    return {"name": "box.jpg", "mimeType": "image/jpeg", "buffer": data.getvalue()}


def test_admin_adds_edits_and_deletes_a_game(page: Page, unique):
    log_in(page)
    page.get_by_role("link", name="Add game").click()
    page.get_by_role("link", name="Enter it by hand instead").click()
    page.check_width()
    page.get_by_label("Title").fill(unique)
    page.get_by_label("Players, at least").fill("2")
    page.get_by_label("Players, at most").fill("4")
    page.get_by_label("Minutes, at least").fill("30")
    page.get_by_label("Minutes, at most").fill("45")
    page.get_by_label("Photo of the box").set_input_files(photo())
    page.get_by_label("English description").fill("First line\nSecond line")
    complexity = page.get_by_role("slider", name="Complexity")
    expect(complexity).to_have_attribute("aria-valuetext", "Not at all")
    complexity.fill("3.5")
    expect(complexity).to_have_attribute("aria-valuetext", "3.5")
    page.get_by_role("group", name="Dice").get_by_label("Dice Rolling").check()
    page.get_by_label("New tags").fill("Engine Building")
    page.get_by_role("button", name="Save").click()

    expect(page.get_by_role("heading", name=unique)).to_be_visible()
    expect(page.get_by_text("2–4 players")).to_be_visible()
    expect(page.get_by_text("3.5 out of 5")).to_be_visible()
    expect(page.locator(".tags li")).to_have_text(["Dice Rolling", "Engine Building"])
    expect(page.get_by_text("Counts as: Dice")).to_be_visible()
    cover = page.locator("img.cover")
    expect(cover).to_be_visible()
    assert cover.evaluate("image => image.decode().then(() => image.naturalWidth)") == 900
    page.check_width()

    page.get_by_role("link", name="Back").click()
    expect(page.get_by_role("link", name=unique)).to_be_visible()
    page.check_width()
    page.get_by_role("link", name=unique).click()
    page.get_by_role("link", name="Edit").click()
    expect(complexity).to_have_value("3.5")
    expect(page.get_by_label("Dice Rolling")).to_be_checked()
    page.get_by_label("Players, at most").fill("5")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_text("2–5 players")).to_be_visible()

    page.get_by_role("link", name="Edit").click()
    page.get_by_role("link", name="Delete").click()
    page.get_by_role("button", name="Delete").click()
    expect(page.get_by_role("heading", name="Games")).to_be_visible()
    expect(page.get_by_role("link", name=unique)).to_have_count(0)


def test_game_form_fits_the_screen_in_german(page: Page):
    log_in(page)
    page.get_by_role("button", name="Deutsch").click()
    page.get_by_role("link", name="Spiel hinzufügen").click()
    page.get_by_role("link", name="Ohne Suche von Hand eingeben").click()
    expect(page.get_by_label("Personen, mindestens")).to_be_visible()
    page.check_width()


def test_visitors_see_no_admin_links(page: Page):
    page.goto("/games")
    expect(page.get_by_role("heading", name="Games")).to_be_visible()
    expect(page.get_by_role("link", name="Add game")).to_have_count(0)


def test_language_switch_asks_before_losing_changes(page: Page):
    log_in(page)
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill("Not saved yet")
    questions = []
    page.once("dialog", lambda dialog: (questions.append(dialog.message), dialog.dismiss()))
    page.get_by_role("button", name="Deutsch").click()
    expect(page.get_by_label("Title")).to_have_value("Not saved yet")
    assert questions == ["Your changes are not saved yet. Switch the language anyway?"]

    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Deutsch").click()
    expect(page.get_by_role("heading", name="Spiel hinzufügen")).to_be_visible()


def test_too_large_photo_is_reported_before_sending(page: Page):
    log_in(page)
    page.goto("/admin/games/new")
    field = page.get_by_label("Photo of the box")
    field.set_input_files({**photo(), "buffer": b"x" * (24 * 1024 * 1024 + 1)})
    assert "larger than 24 MB" in field.evaluate("field => field.validationMessage")
    field.set_input_files(photo())
    assert field.evaluate("field => field.validationMessage") == ""
