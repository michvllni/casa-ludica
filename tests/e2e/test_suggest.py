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
    add_game(page, f"{unique} dice", (1, 2), "Dice Rolling")
    add_game(page, f"{unique} cards", (1, 2), "Card Game")
    page.goto("/profiles/new")
    page.get_by_label("Name").fill(unique)
    page.get_by_role("button", name="Create profile").click()
    page.get_by_role("group", name="Dice").get_by_role("radio", name="I like it").check()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("status")).to_have_text("Saved.")

    page.goto("/")
    page.get_by_role("link", name="What shall we play?").click()
    expect(page.get_by_label(unique)).to_be_checked()
    page.get_by_label("Players").fill("2")
    # Other browser tests add games too, so look past the top three
    page.get_by_label("Number of suggestions").fill("20")
    page.get_by_role("button", name="Show suggestions").click()
    items = page.locator(".suggestions > li").filter(has_text=unique)
    expect(items.first).to_contain_text(f"{unique} dice")
    expect(items.first).to_contain_text("Good fit for: Dice")
    page.check_width()
    page.check_accessibility()

    page.get_by_role("button", name="Deutsch").click()
    expect(page.get_by_role("heading", name="Vorschläge für 2 Personen")).to_be_visible()
    expect(page.get_by_label("Personen", exact=True)).to_have_value("2")
