import io
import re

from PIL import Image
from playwright.sync_api import Page, expect

# The server allows 50 admin logins in 5 minutes, fewer than the browser tests need,
# so the first test logs in with the form and the others reuse its session
ADMIN_SESSIONS = {}


def log_in_with_the_form(page: Page):
    page.goto("/")
    page.locator(".menu summary").click()
    page.get_by_role("link", name="Admin").click()
    page.get_by_label("Password").fill("test-password")
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_role("button", name="Log out")).to_be_visible()


def log_in(page: Page):
    page.goto("/")
    server = page.url
    if server in ADMIN_SESSIONS:
        page.context.add_cookies([ADMIN_SESSIONS[server]])
        page.goto("/admin")
    else:
        log_in_with_the_form(page)
        ADMIN_SESSIONS[server] = next(c for c in page.context.cookies() if c["name"] == "admin")
    expect(page.get_by_role("button", name="Log out")).to_be_visible()


def test_admin_logs_in_and_out(page: Page):
    log_in_with_the_form(page)
    page.get_by_role("button", name="Log out").click()
    expect(page.get_by_role("button", name="Log out")).to_have_count(0)
    page.locator(".menu summary").click()
    expect(page.get_by_role("link", name="Admin")).to_be_visible()
    page.goto("/admin/games/new")
    expect(page.get_by_label("Password")).to_be_visible()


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
    expect(complexity).to_have_attribute("aria-valuetext", "Not rated")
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


GAME_PAGE = re.compile(r"^https?://[^/]+/games/\d+$")


def halves():
    """Left half red, right half blue, so turning and cropping can be checked by colour."""
    image = Image.new("RGB", (900, 600), "blue")
    image.paste("red", (0, 0, 450, 600))
    data = io.BytesIO()
    image.save(data, "JPEG", quality=95)
    return {"name": "box.jpg", "mimeType": "image/jpeg", "buffer": data.getvalue()}


def cover_facts(page):
    """Size of the saved cover and the colours near three of its corners."""
    return page.locator("img.cover").evaluate(
        # From the file, not the <img>: WebKit sometimes draws an <img> it has not painted yet
        # as blank pixels, though decode() has finished
        """async image => {
            const bitmap = await createImageBitmap(await (await fetch(image.src)).blob());
            const [width, height] = [bitmap.width, bitmap.height];
            const canvas = new OffscreenCanvas(width, height);
            const context = canvas.getContext("2d");
            context.drawImage(bitmap, 0, 0);
            const colour = (x, y) => {
                const [r, , b] = context.getImageData(width * x, height * y, 1, 1).data;
                return r > 150 && b < 100 ? "red" : b > 150 && r < 100 ? "blue" : "other";
            };
            return [width, height, colour(0.1, 0.1), colour(0.9, 0.1), colour(0.9, 0.9)];
        }"""
    )


def new_game_with_photo(page, title):
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill(title)
    for label, value in (("Players, at least", "2"), ("Players, at most", "4")):
        page.get_by_label(label).fill(value)
    for label, value in (("Minutes, at least", "20"), ("Minutes, at most", "30")):
        page.get_by_label(label).fill(value)
    page.get_by_label("Photo of the box").set_input_files(halves())
    expect(page.get_by_text("Cropped to 100 % × 100 %")).to_be_visible()


def test_admin_crops_and_turns_the_photo(page: Page, unique):
    log_in(page)
    new_game_with_photo(page, unique)
    page.check_width()
    # Turned right, the red left half is on top (600 × 900); then cut a fifth off the bottom
    page.get_by_role("button", name="Turn right").click()
    page.get_by_role("button", name="Bottom right corner").focus()
    page.keyboard.press("Shift+ArrowUp")
    page.keyboard.press("Shift+ArrowUp")
    expect(page.get_by_text("Cropped to 100 % × 80 %")).to_be_visible()
    page.get_by_role("button", name="Save").click()
    expect(page).to_have_url(GAME_PAGE)
    assert cover_facts(page) == [600, 720, "red", "red", "blue"]

    # A saved cover can be edited again: turned left, red is on the left, blue on the right
    page.get_by_role("link", name="Edit").click()
    page.get_by_role("button", name="Crop or turn the photo").click()
    page.get_by_role("button", name="Turn left").click()
    page.get_by_role("button", name="Save").click()
    expect(page).to_have_url(GAME_PAGE)
    assert cover_facts(page) == [720, 600, "red", "blue", "blue"]


def test_dragging_the_frame_crops(page: Page, unique):
    log_in(page)
    new_game_with_photo(page, unique)
    page.locator(".cover-editor").scroll_into_view_if_needed()
    corner = page.get_by_role("button", name="Top left corner").bounding_box()
    picture = page.locator(".cover-editor canvas").bounding_box()
    start = (corner["x"] + corner["width"] / 2, corner["y"] + corner["height"] / 2)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(start[0] + picture["width"] / 2, start[1], steps=5)
    page.mouse.up()
    expect(page.get_by_text("Cropped to 50 % × 100 %")).to_be_visible()
    page.get_by_role("button", name="Undo cropping and turning").click()
    expect(page.get_by_text("Cropped to 100 % × 100 %")).to_be_visible()
    # Drag the corner again, then move the whole frame back to the left: the red half stays
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(start[0] + picture["width"] / 2, start[1], steps=5)
    page.mouse.up()
    middle = (picture["x"] + picture["width"] * 0.75, picture["y"] + picture["height"] / 2)
    page.mouse.move(*middle)
    page.mouse.down()
    page.mouse.move(middle[0] - picture["width"] / 2, middle[1], steps=5)
    page.mouse.up()
    page.get_by_role("button", name="Save").click()
    expect(page).to_have_url(GAME_PAGE)
    width, height, *colours = cover_facts(page)
    # A mouse drag lands on whole pixels, so the cut can be a pixel off
    assert abs(width - 450) <= 2 and height == 600 and colours == ["red", "red", "red"]


def test_a_double_tap_on_save_saves_once(page: Page, unique):
    log_in(page)
    new_game_with_photo(page, unique)
    page.get_by_role("button", name="Turn right").click()
    page.get_by_role("button", name="Save").dblclick()
    expect(page).to_have_url(GAME_PAGE)
    page.goto("/games")
    expect(page.get_by_role("link", name=unique)).to_have_count(1)


def test_levels_start_unrated_and_moving_a_slider_rates_them(page: Page, unique):
    log_in(page)
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill(unique)
    for label, value in (("Players, at least", "2"), ("Players, at most", "4")):
        page.get_by_label(label).fill(value)
    for label, value in (("Minutes, at least", "20"), ("Minutes, at most", "30")):
        page.get_by_label(label).fill(value)
    luck = page.get_by_role("group", name="Luck", exact=True)
    expect(luck.get_by_label("Not rated")).to_be_checked()
    expect(luck.get_by_role("slider")).to_have_attribute("aria-valuetext", "Not rated")
    page.check_width()
    luck.get_by_role("slider").focus()
    page.keyboard.press("ArrowRight")
    expect(luck.get_by_label("Not rated")).not_to_be_checked()
    page.keyboard.press("ArrowLeft")  # back to 0: rated "not at all"
    planning = page.get_by_role("group", name="Planning")
    planning.get_by_role("slider").focus()
    page.keyboard.press("Home")  # stays at 0, but counts as rating it
    expect(planning.get_by_label("Not rated")).not_to_be_checked()
    planning.get_by_label("Not rated").check()
    expect(luck.get_by_role("slider")).to_have_attribute("aria-valuetext", "Not at all")
    page.get_by_role("button", name="Save").click()
    expect(page).to_have_url(re.compile(r"/games/\d+$"))
    expect(page.get_by_text("0 out of 5")).to_be_visible()
    expect(page.get_by_text("Planning")).to_have_count(0)


def test_required_fields_are_marked(page: Page):
    log_in(page)
    page.goto("/admin/games/new")
    stars = page.locator(".required")
    expect(stars).to_have_count(6)
    expect(page.get_by_label("Title")).to_have_attribute("required", "")
    page.check_width()
    page.screenshot(path=f"test-results/required-{page.context.browser.browser_type.name}.png")


def test_the_form_says_why_it_cant_be_saved(page: Page, unique):
    log_in(page)
    page.goto("/admin/games/new")
    page.get_by_label("Players, at least").fill("0")
    page.get_by_label("Players, at most").fill("100")
    page.get_by_label("Minutes, at least").fill("60")
    page.get_by_label("Minutes, at most").fill("30")
    page.get_by_role("button", name="Save").click()
    summary = page.get_by_role("alert").filter(has_text="Not saved. Please check:")
    expect(summary).to_be_focused()
    expect(summary.get_by_role("listitem")).to_have_text(
        [
            "Title: please fill in",
            "Players, at least: at least 1",
            "Players, at most: at most 99",
            "Minutes, at most can't be less than Minutes, at least",
        ]
    )
    expect(page).to_have_url(re.compile(r"/admin/games/new$"))
    title = page.get_by_label("Title")
    expect(title).to_have_attribute("aria-invalid", "true")
    expect(title).to_have_accessible_description("Title: please fill in")
    summary.get_by_role("link", name="Title: please fill in").click()
    expect(title).to_be_focused()
    page.check_width()
    page.screenshot(path=f"test-results/not-saved-{page.context.browser.browser_type.name}.png")

    # The message under a field isn't part of its name
    expect(page.get_by_role("spinbutton", name="Players, at most", exact=True)).to_have_attribute(
        "aria-invalid", "true"
    )

    # Partly fixed: the title's message goes, the others stay once each
    title.fill(unique)
    page.get_by_role("button", name="Save").click()
    expect(summary.get_by_role("listitem")).to_have_count(3)
    expect(title).not_to_have_attribute("aria-invalid", "true")
    expect(page.locator("#error-title")).to_have_count(0)
    expect(page.locator("#error-max_players")).to_have_count(1)

    # Fixed, it saves
    page.get_by_label("Players, at least").fill("2")
    page.get_by_label("Players, at most").fill("4")
    page.get_by_label("Minutes, at most").fill("90")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name=unique)).to_be_visible()


def test_looking_up_shows_that_it_is_searching(page: Page, unique):
    log_in(page)
    page.goto("/admin/games/find")
    # The made-up BGDB takes two seconds for this search
    page.get_by_role("searchbox", name="Title").fill(f"Slow{unique}")
    # Locators wait for the next page, so the waiting page is read from inside, right away
    state = page.get_by_role("button", name="Look up").last.evaluate(
        """button => new Promise(done => {
            button.click();
            setTimeout(() => done([button.textContent, button.disabled,
                                   button.getAttribute("aria-busy"),
                                   getComputedStyle(button, "::before").animationName]), 100);
        })"""
    )
    assert state == ["Searching…", True, "true", "turn"]
    expect(page.get_by_text(f"Slow{unique} – Sonderausgabe")).to_be_visible()
    # The results page has its button back
    expect(page.get_by_role("button", name="Look up").last).to_be_enabled()


def test_lending_a_game_and_getting_it_back(page: Page, unique):
    borrower = f"Anna{unique}"
    page.goto("/profiles/new")
    page.get_by_label("Name").fill(borrower)
    page.get_by_role("button", name="Create profile").click()
    expect(page.get_by_role("heading", name="My preferences")).to_be_visible()
    log_in(page)
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill(unique)
    for label, value in (("Players, at least", "2"), ("Players, at most", "4")):
        page.get_by_label(label).fill(value)
    for label, value in (("Minutes, at least", "20"), ("Minutes, at most", "30")):
        page.get_by_label(label).fill(value)
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name=unique)).to_be_visible()

    page.get_by_label("Lend to").select_option(label=borrower)
    page.get_by_role("button", name="Lend", exact=True).click()
    expect(page.get_by_text(f"Lent to {borrower} since")).to_be_visible()
    page.check_width()
    page.screenshot(path=f"test-results/lent-{page.context.browser.browser_type.name}.png")
    page.goto(f"/games?q={unique}")
    expect(page.get_by_text(f"Lent to {borrower}")).to_be_visible()
    page.goto("/me")
    borrowed = page.get_by_role("region", name="Games you borrowed")
    expect(borrowed.get_by_role("link", name=unique)).to_be_visible()

    borrowed.get_by_role("link", name=unique).click()
    page.get_by_role("button", name="Returned").click()
    expect(page.get_by_text("Lent to")).to_have_count(0)
    expect(page.get_by_label("Lend to")).to_be_visible()


def test_a_game_gets_a_location(page: Page, unique):
    log_in(page)
    page.goto("/admin")
    page.get_by_role("link", name="Locations").click()
    page.get_by_label("New location").fill(f"Shelf {unique}")
    page.get_by_role("button", name="Add").click()
    expect(page.get_by_role("status")).to_have_text("Added.")
    page.check_width()
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill(unique)
    for label, value in (("Players, at least", "2"), ("Players, at most", "4")):
        page.get_by_label(label).fill(value)
    for label, value in (("Minutes, at least", "20"), ("Minutes, at most", "30")):
        page.get_by_label(label).fill(value)
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name=unique)).to_be_visible()

    page.get_by_label("Location").select_option(label=f"Shelf {unique}")
    page.get_by_role("button", name="Set location").click()
    expect(page.get_by_text(f"Location: Shelf {unique}")).to_be_visible()
    expect(page.get_by_label("Location")).to_have_value(re.compile(r"\d+"))
    page.check_width()
    page.screenshot(path=f"test-results/location-{page.context.browser.browser_type.name}.png")
    page.get_by_label("Location").select_option(label="No location")
    page.get_by_role("button", name="Set location").click()
    expect(page.get_by_text("Location: ")).to_have_count(0)


def test_sorting_and_tiles(page: Page, unique):
    log_in(page)
    for title, communication in ((f"{unique}a", "1"), (f"{unique}b", "4")):
        page.goto("/admin/games/new")
        page.get_by_label("Title").fill(title)
        for label, value in (("Players, at least", "2"), ("Players, at most", "4")):
            page.get_by_label(label).fill(value)
        for label, value in (("Minutes, at least", "20"), ("Minutes, at most", "30")):
            page.get_by_label(label).fill(value)
        slider = page.get_by_role("slider", name="Communication")
        slider.fill(communication)
        page.get_by_role("button", name="Save").click()
        expect(page.get_by_role("heading", name=title)).to_be_visible()

    page.goto(f"/games?q={unique}")
    games = page.locator(".games strong")
    expect(games).to_have_text([f"{unique}a", f"{unique}b"])
    # Choosing shows the list right away, no button needed; a level starts most first (D108)
    expect(page.get_by_label("Order")).to_have_value("asc")  # titles A-Z
    page.get_by_label("Sort by").select_option(label="Communication")
    expect(page).to_have_url(re.compile(r"sort=communication"))
    expect(games).to_have_text([f"{unique}b", f"{unique}a"])
    page.get_by_label("Order").select_option(label="Ascending")
    expect(page).to_have_url(re.compile(r"order=asc"))
    expect(games).to_have_text([f"{unique}a", f"{unique}b"])
    page.get_by_label("Order").select_option(label="Descending")
    expect(page).to_have_url(re.compile(r"order=desc"))
    expect(games).to_have_text([f"{unique}b", f"{unique}a"])

    page.get_by_role("group", name="View").get_by_role("link", name="Tiles").click()
    expect(page.locator("ul.games.tiles")).to_be_visible()
    expect(games).to_have_text([f"{unique}b", f"{unique}a"])  # the sort stays
    page.check_width()
    page.locator("ul.games").screenshot(
        path=f"test-results/tiles-{page.context.browser.browser_type.name}.png"
    )
    page.goto("/games")
    expect(page.locator("ul.games.tiles")).to_be_visible()  # remembered
    page.get_by_role("link", name="List").click()
    expect(page.locator("ul.games.tiles")).to_have_count(0)
