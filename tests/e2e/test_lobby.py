import re

from playwright.sync_api import Browser, Page, expect


def create_profile(page: Page, name: str):
    page.goto("/profiles/new")
    page.get_by_label("Name").fill(name)
    page.get_by_role("button", name="Create profile").click()
    expect(page.get_by_role("heading", name="My preferences")).to_be_visible()


def second_phone(page: Page, browser: Browser, base_url: str) -> Page:
    """Another device in the same browser engine, with its own cookies."""
    viewport = page.viewport_size
    context = browser.new_context(base_url=base_url, viewport=viewport, locale="en-US")
    other = context.new_page()
    other.set_default_timeout(5000)
    return other


def test_two_phones_see_each_other_live(page: Page, browser: Browser, base_url, unique):
    create_profile(page, f"{unique}A")
    page.goto("/")
    page.get_by_role("main").get_by_role("link", name="Lobbies").click()
    page.check_width()
    page.get_by_label("Number of suggestions").fill("2")
    page.get_by_role("button", name="Open a lobby").click()
    expect(page).to_have_url(re.compile(r"/lobbies/[A-Z]{4}$"))
    code = page.url.rsplit("/", 1)[1]
    members = page.locator(".member-list li")
    expect(members).to_have_count(1)
    page.check_width()

    page.get_by_role("button", name="Leave lobby").focus()
    other = second_phone(page, browser, base_url)
    try:
        create_profile(other, f"{unique}B")
        other.goto("/lobbies")
        other.get_by_label("Code").fill(code.lower())
        other.get_by_role("button", name="Join", exact=True).click()
        other.get_by_role("button", name=f"Join as {unique}B").click()
        expect(other.locator(".member-list li")).to_have_count(2)

        # The first phone updates without reloading
        expect(members).to_have_count(2, timeout=8000)
        expect(members.nth(1)).to_have_text(f"{unique}B")
        # Focus stays where it was, and screen readers get a short note
        expect(page.get_by_role("button", name="Leave lobby")).to_be_focused()
        expect(page.get_by_role("status")).to_have_text(f"In the lobby: {unique}A, {unique}B.")

        other.get_by_role("button", name="Leave lobby").click()
        expect(members).to_have_count(1, timeout=8000)

        # When the host leaves, the next person gets the controls without reloading
        other.goto(f"/lobbies/{code}")
        other.get_by_role("button", name=f"Join as {unique}B").click()
        expect(members).to_have_count(2, timeout=8000)
        page.get_by_role("button", name="Leave lobby").click()
        expect(other.get_by_text("Settings")).to_be_visible(timeout=8000)
        # In sight, not folded into the settings (D132)
        expect(other.get_by_role("button", name="Close lobby")).to_be_visible()
        other.once("dialog", lambda dialog: dialog.accept())
        other.get_by_role("button", name="Close lobby").click()
        expect(other).to_have_url(re.compile(r"/lobbies$"))
        page.goto(f"/lobbies/{code}")
        expect(page.get_by_role("heading", name="Lobby ended")).to_be_visible()
    finally:
        other.context.close()


def test_two_phones_vote(page: Page, browser: Browser, base_url, unique):
    from test_catalog import log_in  # noqa: PLC0415

    log_in(page)
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill(f"{unique} game")
    page.get_by_label("Players, at least").fill("1")
    page.get_by_label("Players, at most").fill("8")
    page.get_by_label("Minutes, at least").fill("20")
    page.get_by_label("Minutes, at most").fill("40")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name=f"{unique} game")).to_be_visible()
    create_profile(page, f"{unique}A")
    page.goto("/lobbies")
    page.get_by_label("Number of suggestions").fill("2")
    page.get_by_role("button", name="Open a lobby").click()
    code = page.url.rsplit("/", 1)[1]

    other = second_phone(page, browser, base_url)
    try:
        create_profile(other, f"{unique}B")
        other.goto(f"/lobbies/{code}")
        other.get_by_role("button", name=f"Join as {unique}B").click()
        expect(other.get_by_text("Whoever runs the lobby starts the vote.")).to_be_visible()
        page.check_accessibility(other)

        page.reload()
        page.check_accessibility()
        page.get_by_role("button", name="Start the vote").click()
        expect(page.get_by_role("heading", name="Round 1 of 3")).to_be_visible()
        expect(other.get_by_role("heading", name="Round 1 of 3")).to_be_visible(timeout=8000)
        page.check_width()

        first = page.locator(".options li").first.locator("strong").inner_text()
        page.get_by_role("button", name=f"Vote for {first}").click()
        expect(page.get_by_role("button", name="Your choice ✓")).to_be_visible()
        expect(other.locator("p.hint", has_text="1 of 2 have voted.")).to_be_visible(timeout=8000)
        expect(other.get_by_role("status")).to_contain_text("Round 1 of 3: 1 of 2 have voted.")
        page.check_accessibility()
        page.check_accessibility(other)
        other.get_by_role("button", name=f"Vote for {first}").click()

        for phone in (page, other):
            expect(phone.get_by_role("heading", name=first)).to_be_visible(timeout=8000)
            expect(phone.locator(".winner")).to_contain_text("You're playing:")
        page.check_width()
        page.check_accessibility()

        # The host logs the play; the other phone can rate it right away
        page.get_by_role("button", name="We're playing it").click()
        expect(other.get_by_role("heading", name="How was it?")).to_be_visible(timeout=8000)
        other.get_by_role("button", name="4 of 5 stars").click()
        expect(other.get_by_role("button", name="4 of 5 stars")).to_have_attribute(
            "aria-pressed", "true"
        )
        page.check_width()
        page.check_accessibility(other)
        other.goto("/me/plays")  # with the play just logged
        expect(other.locator("ul.plays > li").first).to_be_visible()
        page.check_accessibility(other)
        other.goto(f"/lobbies/{code}")

        # A new vote brings every phone back to the start
        page.get_by_role("button", name="Vote again").click()
        expect(page.get_by_role("button", name="Start the vote")).to_be_visible()
        expect(other.get_by_text("Whoever runs the lobby starts the vote.")).to_be_visible(
            timeout=8000
        )

        # The host counts the votes without waiting for everyone, after a question (D132)
        page.get_by_role("button", name="Start the vote").click()
        expect(other.get_by_role("heading", name="Round 1 of 3")).to_be_visible(timeout=8000)
        count = page.get_by_role("button", name="Count the votes now")
        expect(count).to_be_disabled()
        expect(count).to_have_accessible_description(re.compile("Possible once someone has voted"))
        first = other.locator(".options li").first.locator("strong").inner_text()  # games change
        other.get_by_role("button", name=f"Vote for {first}").click()
        expect(count).to_be_enabled(timeout=8000)
        questions = []

        def answer(dialog):
            questions.append(dialog.message)
            dialog.dismiss() if len(questions) == 1 else dialog.accept()

        page.on("dialog", answer)
        count.click()  # dismissed: the vote goes on
        expect(page.get_by_role("heading", name="Round 1 of 3")).to_be_visible()
        expect(count).to_be_enabled()
        expect(other.get_by_role("heading", name="Round 1 of 3")).to_be_visible()
        count.click()
        assert questions == ["Only 1 of 2 has voted. Count the votes anyway?"] * 2
        for phone in (page, other):
            expect(phone.get_by_role("heading", name=first)).to_be_visible(timeout=8000)
        page.check_accessibility()
        page.check_width()
    finally:
        other.context.close()


def test_suggest_from_the_game_list(page: Page, unique):
    from test_catalog import log_in  # noqa: PLC0415

    log_in(page)
    page.goto("/admin/games/new")
    page.get_by_label("Title").fill(f"{unique} extra")
    page.get_by_label("Players, at least").fill("1")
    page.get_by_label("Players, at most").fill("8")
    page.get_by_label("Minutes, at least").fill("20")
    page.get_by_label("Minutes, at most").fill("40")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name=f"{unique} extra")).to_be_visible()
    create_profile(page, f"{unique}A")
    page.goto("/lobbies")
    page.get_by_label("Number of suggestions").fill("1")
    page.get_by_role("button", name="Open a lobby").click()

    page.get_by_role("link", name="Browse all games and suggest").click()
    page.get_by_label("Search").fill(unique)
    page.get_by_role("button", name="Show").click()
    page.check_width()
    button = page.get_by_role("button", name=f"Suggest {unique} extra")
    if button.count() == 0:  # it may be the one automatic suggestion
        expect(page.get_by_text("Already among the suggestions")).to_be_visible()
        return
    button.click()
    expect(page.get_by_role("status").first).to_have_text("Suggested.")
    expect(page.get_by_label("Search")).to_have_value(unique)
    page.get_by_role("link", name="Back to the lobby").click()
    expect(page.get_by_text(f"Suggested by {unique}A")).to_be_visible()
    page.get_by_role("button", name="Start the vote").click()
    expect(page.get_by_role("button", name=f"Vote for {unique} extra")).to_be_visible()
    expect(page.locator(".options > li")).to_have_count(2)  # 1 automatic + 1 suggested


def test_guest_joins_from_the_lobby_address(page: Page, browser: Browser, base_url, unique):
    create_profile(page, f"{unique}A")
    page.goto("/lobbies")
    page.get_by_role("button", name="Open a lobby").click()
    code = page.url.rsplit("/", 1)[1]
    page.get_by_text("QR code for joining").click()
    qr = page.get_by_role("img", name=f"QR code with the address of lobby {code}")
    expect(qr).to_be_visible()
    assert qr.evaluate("img => img.naturalWidth") > 0
    members = page.locator(".member-list li")

    guest = second_phone(page, browser, base_url)
    try:
        guest.goto(f"/lobbies/{code}")  # what the QR code opens
        guest.get_by_label("Name").fill(f"{unique}G")
        guest.locator("fieldset.feature").first.get_by_role("radio", name="I like it").check()
        guest.get_by_role("button", name="Join as a guest").click()
        expect(guest.locator(".member-list li")).to_have_count(2)
        expect(members).to_have_count(2, timeout=8000)
        expect(members.nth(1)).to_have_text(f"{unique}G")
        guest.goto("/me")
        expect(guest.get_by_text("You're here as a guest.")).to_be_visible()
    finally:
        guest.context.close()
