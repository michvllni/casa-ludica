import pytest
from playwright.sync_api import Page, expect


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
    luck = page.get_by_role("group", name="Luck")
    expect(dice.get_by_text("Don't care")).to_be_visible()
    expect(luck.get_by_label("Don't care")).to_be_checked()
    expect(luck.get_by_role("slider")).to_have_attribute("aria-valuetext", "Don't care")
    luck.get_by_role("slider").fill("1")
    expect(luck.get_by_label("Don't care")).not_to_be_checked()
    expect(luck.get_by_role("slider")).to_have_attribute("aria-valuetext", "1")

    dice.get_by_role("slider").fill("4.5")
    expect(dice.get_by_text("4.5")).to_be_visible()
    cards.get_by_label("No thanks").check()
    length = page.get_by_role("slider", name="Preferred game length")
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
    page.get_by_role("link", name="My preferences").click()
    expect(dice.get_by_role("slider")).to_have_value("4.5")
    expect(dice.get_by_text("4.5")).to_be_visible()
    expect(cards.get_by_label("No thanks")).to_be_checked()
    expect(luck.get_by_role("slider")).to_have_value("1")
    expect(luck.get_by_label("Don't care")).not_to_be_checked()
    expect(length).to_have_value("90")
    expect(page.get_by_text("90 min")).to_be_visible()


def test_slider_moves_in_half_steps_and_clears_no_thanks(page: Page, unique):
    create_profile(page, unique)
    dice = page.get_by_role("group", name="Dice")
    slider = dice.get_by_role("slider", name="Dice")
    dice.get_by_label("No thanks").check()
    expect(slider).to_have_attribute("aria-valuetext", "No thanks")

    slider.focus()
    slider.press("ArrowRight")
    expect(slider).to_have_value("0.5")
    expect(slider).to_have_attribute("aria-valuetext", "0.5")
    expect(dice.get_by_label("No thanks")).not_to_be_checked()
    slider.press("End")
    expect(slider).to_have_value("5")


def test_preferences_fit_the_screen_in_german(page: Page, unique):
    create_profile(page, unique)
    page.get_by_role("button", name="Deutsch").click()
    talk = page.get_by_role("group", name="Kommunikation")
    expect(talk).to_be_visible()
    expect(talk).to_have_accessible_description(
        "Wie viel man miteinander redet, erklärt, verhandelt oder sich abspricht."
    )
    talk.get_by_role("slider").fill("2.5")
    expect(talk.get_by_text("2,5")).to_be_visible()
    # Direct conflict is a feature now (D85), with "no thanks"
    conflict = page.get_by_role("group", name="Direkte Konfrontation")
    expect(conflict.get_by_label("Nein danke")).to_be_visible()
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
    dice = page.get_by_role("slider", name="Dice")
    box = dice.bounding_box()
    middle = box["y"] + box["height"] / 2
    swipe(box["x"] + 12, middle, box["x"] + box["width"] - 2, middle)
    expect(dice).to_have_value("5")

    # Swiping up over a slider scrolls the page and leaves the rating alone
    cards = page.get_by_role("group", name="Cards")
    cards.get_by_label("No thanks").check()
    box = cards.get_by_role("slider").bounding_box()
    x, y = box["x"] + box["width"] * 0.8, box["y"] + box["height"] / 2
    swipe(x, y, x, y - 200)
    page.wait_for_function("window.scrollY > 50")
    expect(cards.get_by_role("slider")).to_have_value("0")
    expect(cards.get_by_label("No thanks")).to_be_checked()
