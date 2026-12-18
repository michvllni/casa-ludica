import re

from playwright.sync_api import Page, expect
from test_catalog import log_in


def test_admin_links_a_game_to_bgg(page: Page, unique):
    log_in(page)
    # A game without its own photo, minimum age or description
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill(unique)
    for label, value in (("Players, at least", "2"), ("Players, at most", "4")):
        page.get_by_label(label).fill(value)
    for label, value in (("Minutes, at least", "20"), ("Minutes, at most", "30")):
        page.get_by_label(label).fill(value)
    page.get_by_role("button", name="Save").click()
    expect(page).to_have_url(re.compile(r"/games/\d+$"))
    game_page = page.url

    page.get_by_role("link", name="Edit").click()
    page.get_by_role("link", name="Find on BoardGameGeek").click()
    page.check_width()
    # BGG is asked at most every few seconds, so the answers take a while
    page.get_by_role("button", name=f"Link to {unique}").click(timeout=20000)
    expect(page.get_by_text("Linked to")).to_be_visible(timeout=20000)
    page.check_width()

    page.goto(game_page)
    cover = page.locator("img.cover")
    expect(cover).to_have_attribute("src", re.compile(r"^/covers/bgg/\d+\.jpg$"))
    assert cover.evaluate("image => image.decode().then(() => image.naturalWidth)") == 300
    expect(page.get_by_text("Ages 10 and up (according to BGG)")).to_be_visible()
    expect(page.get_by_text("Best with 3, 4 players")).to_be_visible()
    expect(page.get_by_role("link", name="Data from BoardGameGeek")).to_have_attribute(
        "href", re.compile(r"^https://boardgamegeek\.com/boardgame/\d+$")
    )
    powered = page.get_by_role("contentinfo").get_by_role("link", name="Powered by BGG")
    expect(powered).to_be_visible()
    # BGG's own logo, loaded and shown at a readable size
    logo = powered.get_by_role("img", name="Powered by BGG")
    assert logo.evaluate("image => image.decode().then(() => image.naturalWidth)") == 200
    assert logo.bounding_box()["height"] >= 24
    # Its lettering is dark, so in dark mode it sits on white
    page.emulate_media(color_scheme="dark")
    background = "element => getComputedStyle(element).backgroundColor"
    assert powered.evaluate(background) == "rgb(255, 255, 255)"
    page.emulate_media(color_scheme="light")
    page.check_width()

    # Unlinking takes all of it away again
    page.get_by_role("link", name="Edit").click()
    page.get_by_role("button", name="Unlink").click()
    expect(page.get_by_role("link", name="Find on BoardGameGeek")).to_be_visible()
    page.goto(game_page)
    expect(page.locator("img.cover")).to_have_count(0)
    expect(page.get_by_text("according to BGG")).to_have_count(0)
