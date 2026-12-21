import re

from playwright.sync_api import Page, expect
from test_catalog import log_in


def test_home_and_language_switch(page: Page):
    page.goto("/")
    expect(page).to_have_title("Casa Ludica")
    expect(page.get_by_role("heading", name="Who are you?")).to_be_visible()

    page.get_by_role("link", name="New profile").click()
    page.get_by_role("button", name="Deutsch").click()
    expect(page.get_by_role("heading", name="Neues Profil")).to_be_visible()
    expect(page.locator("html")).to_have_attribute("lang", "de")
    expect(page.get_by_role("button", name="Deutsch")).to_have_attribute("aria-pressed", "true")
    page.check_width()

    page.reload()
    expect(page.get_by_role("heading", name="Neues Profil")).to_be_visible()


def test_static_files_load(page: Page):
    statuses = {}
    page.on("response", lambda r: statuses.update({r.url.rsplit("/", 1)[-1]: r.status}))
    page.goto("/")
    assert statuses["style.css"] == 200
    assert statuses["icon.svg"] == 200


def test_menu_opens_navigates_and_closes(page: Page):
    page.goto("/")
    menu = page.locator(".menu summary")
    expect(menu).to_have_accessible_name("Menu")
    lobbies = page.get_by_role("navigation", name="Menu").get_by_role("link", name="Lobbies")
    expect(lobbies).to_be_hidden()

    menu.click()
    expect(lobbies).to_be_visible()
    expect(page.get_by_role("link", name="Home", exact=True)).to_have_attribute(
        "aria-current", "page"
    )
    page.check_width()
    page.check_accessibility()

    # Escape closes it and gives the focus back to the button
    page.keyboard.press("Escape")
    expect(lobbies).to_be_hidden()
    expect(menu).to_be_focused()

    # So does a tap anywhere else
    menu.click()
    page.locator("main").click(position={"x": 2, "y": 2})
    expect(lobbies).to_be_hidden()

    # The keyboard opens it too, and its links lead to their pages
    menu.focus()
    page.keyboard.press("Enter")
    lobbies.click()
    expect(page).to_have_url(re.compile(r"/lobbies$"))
    expect(page.get_by_role("heading", name="Lobbies", exact=True)).to_be_visible()
    expect(lobbies).to_be_hidden()
    menu.click()
    expect(lobbies).to_have_attribute("aria-current", "page")


def test_menu_stays_on_screen_with_large_text_on_a_small_phone(page: Page):
    page.set_viewport_size({"width": 320, "height": 640})
    page.goto("/")
    page.add_style_tag(content="html { font-size: 140%; }")
    page.locator(".menu summary").click()
    box = page.get_by_role("navigation", name="Menu").bounding_box()
    assert box["x"] >= 0
    assert box["x"] + box["width"] <= 320
    page.check_width()


def test_section_pages_mark_their_menu_entry(page: Page):
    log_in(page)
    page.goto("/admin/games/new")
    page.locator(".menu summary").click()
    expect(page.get_by_role("link", name="Admin")).to_have_attribute("aria-current", "true")
