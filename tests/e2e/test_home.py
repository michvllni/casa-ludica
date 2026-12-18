from playwright.sync_api import Page, expect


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
