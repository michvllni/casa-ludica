import re

from playwright.sync_api import Page, expect
from test_catalog import log_in


def add_game(page: Page, title: str, players: tuple[int, int], *tags: str):
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill(title)
    page.get_by_label("Players, at least").fill(str(players[0]))
    page.get_by_label("Players, at most").fill(str(players[1]))
    page.get_by_label("Minutes, at least").fill("20")
    page.get_by_label("Minutes, at most").fill("40")
    for tag in tags:
        page.get_by_label(tag, exact=True).check()
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name=title)).to_be_visible()


def test_ranked_suggestions_with_reasons(page: Page, unique):
    log_in(page)
    # A player count no other test asks for: the browser tests share one collection, and other
    # tests' 2-player games would crowd these out of the list
    add_game(page, f"{unique} dice", (13, 13), "Dice Rolling")
    add_game(page, f"{unique} cards", (13, 13), "Card Game")
    page.goto("/profiles/new")
    page.get_by_label("Name").fill(unique)
    page.get_by_role("button", name="Create profile").click()
    page.get_by_role("group", name="Dice").get_by_role("radio", name="I like it").check()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("status")).to_have_text("Saved.")

    page.goto("/")
    page.get_by_role("link", name="What shall we play?").click()
    expect(page.get_by_label(unique)).to_be_checked()
    page.get_by_label("Players").fill("13")
    # Other browser tests add games too, so look past the top three
    page.get_by_label("Number of suggestions").fill("20")
    page.get_by_role("button", name="Show suggestions").click()
    items = page.locator(".suggestions > li").filter(has_text=unique)
    expect(items.first).to_contain_text(f"{unique} dice")
    expect(items.first).to_contain_text("Good fit for: Dice")
    page.check_width()
    page.check_accessibility()

    page.get_by_role("button", name="Deutsch").click()
    expect(page.get_by_role("heading", name="Vorschläge für 13 Personen")).to_be_visible()
    expect(page.get_by_label("Personen", exact=True)).to_have_value("13")


def test_own_match_in_the_catalog(page: Page, unique):
    """A logged-in player sees how well each game suits them, and can sort by it (D123)."""
    log_in(page)
    # For more players than other tests ask for, so these games don't crowd their suggestions
    add_game(page, f"{unique} cards", (11, 12), "Card Game")
    add_game(page, f"{unique} dice", (11, 12), "Dice Rolling")
    page.goto("/profiles/new")
    page.get_by_label("Name").fill(unique)
    page.get_by_role("button", name="Create profile").click()
    page.get_by_role("group", name="Dice").get_by_role("radio", name="I like it").check()
    page.get_by_role("group", name="Cards").get_by_role("radio", name="No thanks").check()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("status")).to_have_text("Saved.")

    page.goto(f"/games?q={unique}")
    page.get_by_label("Sort by").select_option("Best match")
    expect(page).to_have_url(re.compile(r"sort=match"))
    games = page.locator("ul.games > li")
    expect(games).to_have_count(2)
    expect(games.first).to_contain_text(f"{unique} dice")
    expect(games.first.locator(".match")).to_have_text(re.compile(r"^Your match: \d+%$"))
    expect(games.last.locator(".match")).to_have_text("Your match: No thanks")
    page.check_width()
    page.check_accessibility()
    page.get_by_role("link", name="Tiles").click()
    expect(games.first.locator(".match")).to_be_visible()
    page.check_width()
    page.check_accessibility()

    games.first.get_by_role("link").click()
    expect(page.locator("p.match")).to_have_text(re.compile(r"^Your match: \d+%$"))
    page.check_width()
    page.check_accessibility()
    page.get_by_role("button", name="Deutsch").click()
    expect(page.locator("p.match")).to_have_text(re.compile(r"^Passt zu dir: \d+ %$"))
