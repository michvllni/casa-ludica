import base64
import contextlib
import functools
import importlib.util
import json
import re
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

SCRIPT = Path(__file__).parents[2] / "scripts" / "build_guest_page.py"


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def guest_page(tmp_path_factory):
    """The built guest page, served on its own, as GitHub Pages would."""
    spec = importlib.util.spec_from_file_location("build_guest_page", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    folder = tmp_path_factory.mktemp("guest-page")
    module.build(folder, "https://app.invalid")
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=folder))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    with contextlib.suppress(Exception):
        server.server_close()


def test_a_guest_prepares_a_profile_before_the_visit(page: Page, guest_page, base_url, unique):
    page.goto(guest_page + "en/")
    expect(page.get_by_role("heading", name="Your game preferences")).to_be_visible()
    name = f"Gast{unique}"
    page.get_by_label("Name").fill(name)
    page.get_by_role("group", name="Dice").get_by_role("radio", name="I like it").check()
    page.get_by_role("group", name="Bluffing").get_by_role("radio", name="No thanks").check()
    page.get_by_role("group", name="Cards").get_by_role("radio", name="Must have").check()
    page.get_by_role("slider", name="Complexity").fill("3")
    page.get_by_role("slider", name="Luck").fill("1")  # very little; no "no thanks" (D115)
    page.get_by_label("Date of birth").fill("2015-12-18")  # (D124)
    page.get_by_role("button", name="Make my link").click()
    heading = page.get_by_role("heading", name="Your link")
    expect(heading).to_be_focused()
    link = page.locator("[data-link]")
    expect(link).to_have_text(re.compile(r"^https://app\.invalid/welcome#[\w-]+$"))
    page.check_width()
    page.check_accessibility()
    page.screenshot(path=f"test-results/guest-page-{page.context.browser.browser_type.name}.png")
    address = link.get_attribute("href")

    # Coming back shows the answers again
    expect(page.get_by_text("open this page again on the same device")).to_be_visible()
    page.reload()
    expect(page.get_by_label("Name")).to_have_value(name)
    expect(page.get_by_label("Date of birth")).to_have_value("2015-12-18")
    expect(link).to_have_attribute("href", address)  # the link is there again too
    expect(
        page.get_by_role("group", name="Dice").get_by_role("radio", name="I like it")
    ).to_be_checked()
    expect(
        page.get_by_role("group", name="Bluffing").get_by_role("radio", name="No thanks")
    ).to_be_checked()
    expect(
        page.get_by_role("group", name="Cards").get_by_role("radio", name="Must have")
    ).to_be_checked()

    # At the visit: the link opens on the app
    page.goto(base_url + "/welcome#" + address.split("#", 1)[1])
    expect(page.get_by_role("heading", name="Welcome!")).to_be_visible()
    answers = page.get_by_role("list", name="Your answers")
    expect(answers).to_contain_text("Dice: I like it")
    expect(answers).to_contain_text("Bluffing: No thanks")
    expect(answers).to_contain_text("Cards: Must have")  # (D130)
    expect(answers).to_contain_text("Complexity: 3 / 5")
    expect(answers).to_contain_text("Luck: 1 / 5")
    expect(answers).to_contain_text(
        re.compile(r"Date of birth: (December 18, 2015|18 December 2015)")
    )
    expect(page.get_by_label("Name")).to_have_value(name)
    assert "#" not in page.url  # the answers leave the address bar
    page.check_accessibility()
    page.screenshot(path=f"test-results/welcome-{page.context.browser.browser_type.name}.png")
    page.get_by_role("button", name="Create profile").click()
    expect(page.get_by_role("heading", name="My preferences")).to_be_visible()
    dice = page.get_by_role("group", name="Dice")
    expect(dice.get_by_role("radio", name="I like it")).to_be_checked()
    cards = page.get_by_role("group", name="Cards")
    expect(cards.get_by_role("radio", name="Must have")).to_be_checked()
    expect(page.get_by_role("slider", name="Complexity")).to_have_value("3")
    expect(page.get_by_role("slider", name="Luck")).to_have_value("1")
    expect(page.get_by_label("Date of birth")).to_have_value("2015-12-18")
    page.get_by_role("slider", name="Luck").scroll_into_view_if_needed()
    page.screenshot(path=f"test-results/levels-{page.context.browser.browser_type.name}.png")

    # The same link again, on a phone that now has a profile: Enter makes a new one, and saving
    # into the phone's profile is a separate form
    page.goto(base_url + "/welcome#" + address.split("#", 1)[1])
    expect(page.get_by_role("heading", name="Or into the profile on this device")).to_be_visible()
    name_field = page.get_by_label("Name")
    buttons = name_field.evaluate("field => [...field.form.querySelectorAll('button')].length")
    assert buttons == 1
    name_field.fill(f"{name}2")
    name_field.press("Enter")
    expect(page.get_by_role("heading", name="My preferences")).to_be_visible()
    expect(page.get_by_role("button", name="Keep my profile")).to_be_visible()  # a new guest


def test_without_a_link_the_welcome_page_offers_a_new_profile(page: Page):
    page.goto("/welcome")
    expect(page.get_by_text("This page opens with the link")).to_be_visible()
    page.get_by_role("link", name="New profile").click()
    expect(page.get_by_role("heading", name="New profile")).to_be_visible()


def test_the_welcome_page_shows_only_answers_that_are_kept(page: Page):
    """D109: a made-up link can't show answers the server would drop."""
    answers = {
        "v": 1,
        "f": {"constructor": 1, "toString": -1},
        "l": {"__proto__": 3},
        "m": 7,
        "b": "2015-02-30",  # no such day: the server drops it, so the page mustn't show it
    }
    fragment = base64.urlsafe_b64encode(json.dumps(answers).encode()).decode().rstrip("=")
    page.goto("/welcome#" + fragment)
    expect(page.get_by_role("button", name="Create profile")).to_be_visible()
    expect(page.locator("[data-answers]")).to_be_hidden()
    answers["m"] = 90
    fragment = base64.urlsafe_b64encode(json.dumps(answers).encode()).decode().rstrip("=")
    page.goto("/welcome#" + fragment)
    page.reload()  # the page took the old answers out of the address, so only the hash changed
    expect(page.locator("[data-answers] li")).to_have_text(["Games up to about: 90 min"])


def test_without_storage_the_page_says_to_keep_the_link(page: Page, guest_page):
    """Private mode may refuse storage: then the page doesn't promise to remember the link."""
    page.add_init_script("Storage.prototype.setItem = () => { throw new Error('refused') }")
    page.goto(guest_page + "en/")
    page.get_by_label("Name").fill("Gus")
    page.get_by_role("button", name="Make my link").click()
    expect(page.get_by_text("This browser can't remember anything")).to_be_visible()
    expect(page.get_by_text("open this page again")).to_have_count(0)
