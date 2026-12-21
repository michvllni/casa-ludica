import functools
import hashlib
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import pytest
from fake_bgdb import serve_fake_bgdb
from fake_bgg import serve_fake_bgg
from fake_gameupc import KEY as GAMEUPC_KEY
from fake_gameupc import serve_fake_gameupc
from playwright.sync_api import Error as PlaywrightError


@pytest.fixture(scope="session")
def fake_bgdb():
    with serve_fake_bgdb() as url:
        yield url


@pytest.fixture(scope="session")
def fake_bgg():
    with serve_fake_bgg() as url:
        yield url


@pytest.fixture(scope="session")
def fake_gameupc():
    with serve_fake_gameupc() as url:
        yield url


@pytest.fixture(scope="session")
def base_url(tmp_path_factory, fake_bgdb, fake_bgg, fake_gameupc):
    """Run the real server on a free port with an empty database."""
    data_dir = tmp_path_factory.mktemp("data")
    log = data_dir / "server.log"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    command = [sys.executable, "-m", "uvicorn", "--factory", "casa_ludica.app:create_app"]
    with log.open("w") as output:
        server = subprocess.Popen(  # noqa: S603
            [*command, "--port", str(port)],
            env={
                **os.environ,
                "CASA_LUDICA_DATA": str(data_dir),
                "CASA_LUDICA_ADMIN_PASSWORD": "test-password",
                # All browser tests make their profiles from one address
                "CASA_LUDICA_NEW_PROFILES": "100000",
                # Browser tests never ask the real BGDB
                "CASA_LUDICA_BGDB_URL": fake_bgdb,
                "CASA_LUDICA_BGDB_TOKEN": "",
                "CASA_LUDICA_BGDB_TOKEN_FILE": "",
                # ... nor the real BGG
                "CASA_LUDICA_BGG_URL": fake_bgg,
                "CASA_LUDICA_BGG_TOKEN": "e2e-bgg-token",
                "CASA_LUDICA_BGG_TOKEN_FILE": "",
                # ... nor the real GameUPC
                "CASA_LUDICA_GAMEUPC_URL": fake_gameupc,
                "CASA_LUDICA_GAMEUPC_TOKEN": GAMEUPC_KEY,
                "CASA_LUDICA_GAMEUPC_TOKEN_FILE": "",
            },
            stdout=output,
            stderr=subprocess.STDOUT,
        )
    try:
        deadline = time.monotonic() + 15
        while True:
            try:
                urllib.request.urlopen(f"{url}/healthz", timeout=1).close()  # noqa: S310
                break
            except urllib.error.URLError, TimeoutError:
                if server.poll() is not None or time.monotonic() > deadline:
                    pytest.fail(f"Server did not start:\n{log.read_text()}")
                time.sleep(0.1)
        yield url
    finally:
        server.terminate()
        server.wait(timeout=10)


# Phones are tested in their own engine; the desktop layout once, in Chromium
COMBINATIONS = {("webkit", "iPhone 15"), ("chromium", "Pixel 7"), ("chromium", "Desktop Chrome")}


@pytest.fixture(params=["iPhone 15", "Pixel 7", "Desktop Chrome"])
def screen(request):
    return request.param


def pytest_collection_modifyitems(config, items):
    def wanted(item):
        # This hook sees all tests, so leave everything alone that isn't a browser test
        params = item.callspec.params if hasattr(item, "callspec") else {}
        if "browser_name" not in params:
            return True
        return (params["browser_name"], params.get("screen")) in COMBINATIONS

    skipped = [item for item in items if not wanted(item)]
    if skipped:
        config.hook.pytest_deselected(items=skipped)
        items[:] = [item for item in items if wanted(item)]


@pytest.fixture
def browser_context_args(browser_context_args, playwright, screen):
    """Screen size, touch and device settings for the chosen screen."""
    settings = {k: v for k, v in playwright.devices[screen].items() if k != "default_browser_type"}
    return {**browser_context_args, **settings, "locale": "en-GB"}


@pytest.fixture(autouse=True)
def no_page_problems(page):
    """Every browser test also fails on script errors, failed requests or sideways scrolling."""
    page.set_default_timeout(5000)
    problems = []

    def check_width():
        extra = page.evaluate(
            "document.documentElement.scrollWidth - document.documentElement.clientWidth"
        )
        if extra > 0:
            problems.append(f"{page.url} is {extra}px too wide")

    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on(
        "response", lambda r: problems.append(f"{r.status} {r.url}") if r.status >= 500 else None
    )

    def failed(request):
        # Leaving a page cancels its live-update connection, pictures still loading and the BGG
        # cover a new game's form is still waiting for; a broken picture shows as an error
        # response instead
        waiting = request.url.endswith("/events") or "/admin/games/new/cover?" in request.url
        if waiting or request.resource_type == "image":
            return
        problems.append(f"failed: {request.url} ({request.failure})")

    page.on("requestfailed", failed)
    page.check_width = check_width
    # Another phone's page (a second context) can be checked through this one as well
    page.check_accessibility = lambda other=None: check_accessibility(other or page)
    yield
    check_width()
    assert problems == []


@pytest.fixture
def unique():
    """A name no other test uses, because all browser tests share one database."""
    return f"T{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args, browser_name):
    """Headless Chromium runs the browser tests faster here without its software GPU."""
    if browser_name == "chromium":
        return {**browser_type_launch_args, "args": ["--disable-gpu"]}
    return browser_type_launch_args


AXE = Path(__file__).parent / "vendor" / "axe-core" / "axe.min.js"
# axe-core 4.14.1 as published on npm (see the vendor README); a changed file fails every check
AXE_SHA256 = "29348999450cdf2849a8e70b7912fc2da85a849da39c0d0d5394f51d4a9ed95c"
# WCAG 2.0, 2.1 and 2.2 A and AA (axe has no rules tagged wcag22a); best practices don't count
AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
SERIOUS = {"serious", "critical"}
AXE_RUN = """tags => axe.run(document, {runOnly: {type: "tag", values: tags},
    resultTypes: ["violations"]}).then(r => r.violations.map(v => ({
    id: v.id, impact: v.impact, help: v.help,
    nodes: v.nodes.map(n => n.target.join(" ")).slice(0, 5)})))"""


@functools.cache
def axe_source() -> str:
    data = AXE.read_bytes()
    assert hashlib.sha256(data).hexdigest() == AXE_SHA256, f"{AXE} is not the checked axe-core"
    return data.decode()


def check_accessibility(page):
    """Fails on serious or critical WCAG findings by axe-core on the page as it is now (D122)."""
    for attempt in (1, 2):
        # A live update may still be reloading the page; axe needs one settled document
        page.wait_for_load_state()
        try:
            if not page.evaluate("typeof window.axe !== 'undefined'"):
                page.add_script_tag(content=axe_source())
            found = page.evaluate(AXE_RUN, AXE_TAGS)
            break
        except PlaywrightError as error:
            if attempt == 2 or "context was destroyed" not in str(error):
                raise
    serious = [v for v in found if v["impact"] in SERIOUS]
    assert serious == [], f"{page.url}: " + "; ".join(
        f"{v['id']} ({v['impact']}): {v['help']} at {', '.join(v['nodes'])}" for v in serious
    )
