from datetime import date

import pytest
from playwright.sync_api import Page, expect
from test_catalog import log_in


def create_profile(page: Page, name: str, pin: str = ""):
    page.goto("/")
    page.get_by_role("link", name="New profile").click()
    page.get_by_label("Name").fill(name)
    page.get_by_label("PIN (optional)").fill(pin)
    page.get_by_role("button", name="Create profile").click()
    expect(page.get_by_role("heading", name="My preferences")).to_be_visible()


def test_set_preferences_and_find_them_again(page: Page, unique):
    create_profile(page, unique)
    page.check_width()
    dice = page.get_by_role("group", name="Dice")
    cards = page.get_by_role("group", name="Cards")
    luck = page.get_by_role("group", name="Luck", exact=True)
    expect(dice.get_by_role("radio", name="Don't care")).to_be_checked()
    # One slider per level: it starts at "Don't care", its far left; no "No thanks" (D115)
    slider = luck.get_by_role("slider")
    expect(luck.get_by_role("checkbox")).to_have_count(0)
    expect(slider).to_have_value("0")
    expect(slider).to_have_attribute("aria-valuetext", "Don't care")
    expect(luck.get_by_text("No thanks")).to_have_count(0)
    slider.focus()
    slider.press("ArrowLeft")
    expect(slider).to_have_value("0")
    slider.press("ArrowRight")
    expect(slider).to_have_attribute("aria-valuetext", "1")  # whole steps (D106)
    planning = page.get_by_role("group", name="Planning").get_by_role("slider")
    planning.fill("4")

    dice.get_by_role("radio", name="I like it").check()
    cards.get_by_role("radio", name="No thanks").check()
    expect(dice.get_by_role("radio", name="I like it")).to_be_checked()
    length = page.get_by_role("slider", name="Games up to about")
    expect(length).to_have_attribute("aria-valuetext", "Any")
    length.press("ArrowRight")
    expect(page.get_by_text("15 min", exact=True)).to_be_visible()
    length.press("End")
    expect(page.get_by_text("180+ min")).to_be_visible()
    length.fill("90")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("status")).to_have_text("Saved.")

    page.goto("/")
    expect(page.get_by_role("heading", name=f"Hello {unique}!")).to_be_visible()
    page.get_by_role("main").get_by_role("link", name="My preferences").click()
    expect(dice.get_by_role("radio", name="I like it")).to_be_checked()
    expect(cards.get_by_role("radio", name="No thanks")).to_be_checked()
    expect(luck.get_by_role("slider")).to_have_value("1")
    expect(planning).to_have_value("4")
    expect(planning).to_have_attribute("aria-valuetext", "4")
    expect(length).to_have_value("90")
    expect(page.get_by_text("90 min")).to_be_visible()


def test_features_are_four_choices_moved_with_arrow_keys(page: Page, unique):
    """No thanks, don't care, liked or must have, chosen like any radio group (D105, D130)."""
    create_profile(page, unique)
    dice = page.get_by_role("group", name="Dice")
    expect(dice.get_by_role("radio")).to_have_count(4)
    expect(dice.get_by_role("radio").last).to_have_accessible_name("Must have")
    expect(dice.get_by_role("slider")).to_have_count(0)
    expect(page.get_by_role("group", name="Board")).to_have_count(0)  # dropped (D105)
    # Same order as the level sliders (D107): no thanks on the left, like on the right
    expect(dice.get_by_role("radio").first).to_have_accessible_name("No thanks")
    dice.get_by_role("radio", name="Don't care").focus()
    page.keyboard.press("ArrowLeft")
    expect(dice.get_by_role("radio", name="No thanks")).to_be_checked()
    expect(dice.get_by_role("radio", name="No thanks")).to_be_focused()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    expect(dice.get_by_role("radio", name="I like it")).to_be_checked()
    page.keyboard.press("ArrowRight")
    expect(dice.get_by_role("radio", name="Must have")).to_be_checked()
    page.get_by_role("group", name="Cards").get_by_role("radio", name="No thanks").check()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("status")).to_have_text("Saved.")
    page.reload()
    expect(dice.get_by_role("radio", name="Must have")).to_be_checked()
    page.check_accessibility()
    page.check_width()
    browser = page.context.browser.browser_type.name
    dice.scroll_into_view_if_needed()
    page.screenshot(path=f"test-results/feature-choices-{browser}.png")
    # A usual phone: two by two, never three and one (D130)
    page.set_viewport_size({"width": 390, "height": 844})
    page.check_width()
    boxes = [r.bounding_box() for r in dice.locator("label").all()]
    assert boxes[0]["y"] == boxes[1]["y"] < boxes[2]["y"] == boxes[3]["y"]
    dice.scroll_into_view_if_needed()
    page.screenshot(path=f"test-results/feature-choices-phone-{browser}.png")
    page.set_viewport_size({"width": 320, "height": 568})
    page.add_style_tag(content="html { font-size: 200% }")
    page.check_width()
    dice.scroll_into_view_if_needed()
    page.screenshot(path=f"test-results/feature-choices-large-{browser}.png")


def test_preferences_fit_the_screen_in_german(page: Page, unique):
    create_profile(page, unique)
    page.get_by_role("button", name="Deutsch").click()
    talk = page.get_by_role("group", name="Kommunikation")
    expect(talk).to_be_visible()
    expect(talk).to_have_accessible_description(
        "Wie viel man miteinander redet, erklärt, verhandelt oder sich abspricht."
    )
    talk.get_by_role("slider").fill("3")
    expect(talk.get_by_text("3", exact=True)).to_be_visible()
    # Direct conflict is a feature now (D85), with "no thanks"
    conflict = page.get_by_role("group", name="Direkte Konfrontation")
    expect(conflict.get_by_role("radio", name="Nein danke")).to_be_visible()
    expect(conflict.get_by_role("radio", name="Mag ich")).to_be_visible()
    page.check_width()


def test_pin_protects_a_profile(page: Page, unique):
    create_profile(page, unique, "4711")
    page.goto("/")
    page.get_by_role("button", name="Switch profile").click()
    page.get_by_role("link", name=unique).click()

    page.get_by_label("PIN").fill("0000")
    page.get_by_role("button", name="Continue").click()
    expect(page.get_by_role("alert")).to_have_text("Wrong PIN.")

    page.get_by_label("PIN").fill("4711")
    page.get_by_role("button", name="Continue").click()
    expect(page.get_by_role("heading", name=f"Hello {unique}!")).to_be_visible()


def test_taken_name_keeps_the_input(page: Page, unique):
    create_profile(page, unique)
    page.goto("/")
    page.get_by_role("button", name="Switch profile").click()
    page.get_by_role("link", name="New profile").click()
    page.get_by_label("Name").fill(unique.lower())
    page.get_by_role("button", name="Create profile").click()
    expect(page.get_by_role("alert")).to_have_text("This name is already taken.")
    expect(page.get_by_label("Name")).to_have_value(unique.lower())


def test_set_and_remove_pin(page: Page, unique):
    create_profile(page, unique)
    page.goto("/")
    page.get_by_role("link", name="PIN protection").click()
    page.get_by_label("New PIN").fill("4711")
    page.get_by_role("button", name="Save PIN").click()
    expect(page.get_by_text("Your profile has a PIN.")).to_be_visible()
    page.check_width()
    page.get_by_role("button", name="Remove PIN").click()
    expect(page.get_by_text("Your profile has no PIN.")).to_be_visible()


def test_focused_control_is_not_behind_the_save_bar(page: Page, unique):
    create_profile(page, unique)
    page.set_viewport_size({"width": 375, "height": 667})
    hidden = page.evaluate("""() => {
        const bar = document.querySelector(".save-bar");
        return [...document.querySelectorAll(".rating input")].filter((input) => {
            input.focus({ preventScroll: true });
            input.scrollIntoView({ block: "nearest" });
            return input.getBoundingClientRect().bottom > bar.getBoundingClientRect().top + 1;
        }).map((input) => input.name);
    }""")
    assert hidden == []


def test_preferences_fit_with_enlarged_text(page: Page, unique):
    create_profile(page, unique)
    page.set_viewport_size({"width": 320, "height": 568})
    page.check_width()
    page.add_style_tag(content="html { font-size: 200% }")
    page.check_width()


def test_scrolling_over_a_slider_does_not_change_it(page: Page, unique, browser_name, screen):
    if browser_name != "chromium" or screen == "Desktop Chrome":
        pytest.skip("Real touch gestures can only be sent to Chromium with a touch screen")
    create_profile(page, unique)
    touch = page.context.new_cdp_session(page)

    def swipe(x, y, to_x, to_y):
        def send(kind, *points):
            touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": list(points)})

        send("touchStart", {"x": x, "y": y})
        for step in range(1, 11):
            part = step / 10
            send("touchMove", {"x": x + (to_x - x) * part, "y": y + (to_y - y) * part})
        send("touchEnd")

    # Dragging sideways sets the slider
    luck = page.get_by_role("slider", name="Luck")
    luck.scroll_into_view_if_needed()
    box = luck.bounding_box()
    middle = box["y"] + box["height"] / 2
    swipe(box["x"] + 12, middle, box["x"] + box["width"] - 2, middle)
    expect(luck).to_have_value("5")

    # Swiping up over a slider scrolls the page and leaves the level alone
    group = page.get_by_role("group", name="Planning")
    group.get_by_role("slider").scroll_into_view_if_needed()
    start = page.evaluate("window.scrollY")
    box = group.get_by_role("slider").bounding_box()
    x, y = box["x"] + box["width"] * 0.8, box["y"] + box["height"] / 2
    swipe(x, y, x, y - 200)
    page.wait_for_function(f"window.scrollY > {start} + 50")
    expect(group.get_by_role("slider")).to_have_value("0")


def test_date_of_birth_fills_the_age_limit(page: Page, unique):
    """D124: the youngest player's age limits the suggestions when no age is typed in."""
    page.goto("/profiles/new")
    page.get_by_label("Name").fill(unique)
    page.get_by_role("button", name="Create profile").click()
    born = page.get_by_label("Date of birth")
    born.fill(f"{date.today().year - 7}-01-01")
    born.scroll_into_view_if_needed()
    page.check_width()
    page.check_accessibility()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("status")).to_have_text("Saved.")
    expect(born).to_have_value(f"{date.today().year - 7}-01-01")

    page.goto("/")
    page.get_by_role("link", name="What shall we play?").click()
    expect(page.get_by_label(unique)).to_be_checked()
    expect(page.get_by_label("Youngest player (age)")).to_have_attribute("placeholder", "7")
    page.check_accessibility()


def test_the_admin_reads_a_profiles_answers(page: Page, unique):
    """Read only, on the profile's admin page (D131)."""
    create_profile(page, unique)
    page.get_by_role("group", name="Dice").get_by_role("radio", name="Must have").check()
    page.get_by_role("group", name="Cards").get_by_role("radio", name="No thanks").check()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("status")).to_have_text("Saved.")
    log_in(page)
    page.goto("/admin/profiles")
    page.get_by_role("link", name=unique).click()
    answers = page.get_by_role("region", name="Preferences")
    expect(answers).to_be_visible()
    expect(answers.locator("dt", has_text="Must have").locator("+ dd")).to_have_text("Dice")
    expect(answers.locator("dt", has_text="No thanks").locator("+ dd")).to_have_text("Cards")
    expect(answers.get_by_role("radio")).to_have_count(0)
    page.check_accessibility()
    page.check_width()
    browser = page.context.browser.browser_type.name
    page.screenshot(path=f"test-results/admin-answers-{browser}.png", full_page=True)
    page.set_viewport_size({"width": 390, "height": 844})
    page.check_width()
    page.screenshot(path=f"test-results/admin-answers-phone-{browser}.png", full_page=True)


def test_the_menu_opens_after_editing_preferences(page: Page, unique):
    """Smoke test for the iPhone report: after editing, the menu button didn't react (D133)."""
    create_profile(page, unique)
    page.get_by_role("group", name="Dice").get_by_role("radio", name="I like it").check()
    page.get_by_role("slider", name="Luck").fill("3")
    page.get_by_label("Date of birth").focus()
    page.get_by_role("group", name="Cards").get_by_role("radio", name="No thanks").focus()
    page.wait_for_timeout(400)  # after the page lined itself up again
    page.evaluate("window.scrollTo(0, 0)")
    page.locator(".menu summary").click()
    menu = page.get_by_role("navigation", name="Menu")
    expect(menu).to_be_visible()
    expect(menu.get_by_role("link", name="Lobbies")).to_be_visible()
    page.locator(".menu summary").click()
    expect(menu).to_be_hidden()


def test_a_cancelled_touch_puts_the_slider_back(page: Page, unique):
    """A touch that turns into scrolling undoes its change, a frame later (D133)."""
    create_profile(page, unique)
    luck = page.get_by_role("group", name="Luck")
    slider = luck.get_by_role("slider")
    slider.fill("2")
    slider.dispatch_event("pointerdown", {"pointerType": "touch"})
    slider.dispatch_event("pointerdown", {"pointerType": "touch"})  # a second finger
    slider.fill("4")
    slider.dispatch_event("pointercancel", {"pointerType": "touch"})
    expect(slider).to_have_value("2")
    expect(luck.locator(".value")).to_have_text("2")
    # A cancel without a touch that started here changes nothing and raises no error
    slider.fill("5")
    slider.dispatch_event("pointercancel", {"pointerType": "touch"})
    page.wait_for_timeout(100)
    expect(slider).to_have_value("5")
