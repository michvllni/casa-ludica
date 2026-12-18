from playwright.sync_api import Page, expect
from test_catalog import log_in


def add_game(page: Page, title: str, players: tuple[int, int], tag: str):
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill(title)
    page.get_by_label("Players, at least").fill(str(players[0]))
    page.get_by_label("Players, at most").fill(str(players[1]))
    page.get_by_label("Minutes, at least").fill("20")
    page.get_by_label("Minutes, at most").fill("40")
    page.get_by_label(tag, exact=True).check()
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name=title)).to_be_visible()


def test_search_and_filter_the_collection(page: Page, unique):
    log_in(page)
    add_game(page, f"{unique} Würfelspaß", (1, 2), "Dice Rolling")
    add_game(page, f"{unique} Kartenrunde", (3, 5), "Card Game")
    page.goto("/games")
    page.get_by_label("Search").fill(f"{unique} wurfel")
    page.get_by_role("button", name="Show").click()
    expect(page.locator(".games li")).to_have_count(1)
    expect(page.get_by_role("status")).to_contain_text("1 of")
    page.check_width()

    page.get_by_label("Search").fill(unique)
    page.get_by_text("Filters").click()
    page.get_by_label("Players").fill("4")
    page.get_by_label("Cards").check()
    page.get_by_role("button", name="Show").click()
    expect(page.locator(".games li strong")).to_have_text([f"{unique} Kartenrunde"])
    page.check_width()
    page.get_by_role("link", name="All games").click()
    expect(page.get_by_label("Search")).to_have_value("")
