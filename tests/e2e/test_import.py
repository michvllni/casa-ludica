import json
import random
import re

from playwright.sync_api import Page, expect
from test_catalog import log_in


def new_barcode():
    """A made-up EAN-13 with a correct check digit, different for every test."""
    digits = [4, 0, 0, 6, *(random.randrange(10) for _ in range(8))]  # noqa: S311
    total = sum(d * (3 if i % 2 else 1) for i, d in enumerate(digits))
    return "".join(map(str, digits)) + str((10 - total % 10) % 10)


def test_admin_adds_a_game_by_barcode_and_title(page: Page, unique):
    barcode = new_barcode()
    log_in(page)
    page.get_by_role("link", name="Add game").click()
    page.get_by_role("textbox", name="Barcode (EAN)").fill(barcode)
    page.get_by_role("button", name="Look up").first.click()
    expect(page.get_by_text("BGDB doesn't know this barcode yet")).to_be_visible()
    page.check_width()

    page.get_by_role("searchbox", name="Title").fill(unique)
    page.get_by_role("button", name="Look up").last.click()
    expect(page.get_by_text(f"{unique} – Sonderausgabe")).to_be_visible()
    expect(page.get_by_text(f"Barcode {barcode} is saved with the game.")).to_be_visible()
    expect(page.get_by_text("249 of 250 BGDB game lookups left this week.")).to_be_visible()
    page.check_width()
    page.get_by_role("link", name=f"Add: {unique} – Sonderausgabe").click()

    expect(page.get_by_text("Filled in from BGDB.")).to_be_visible()
    expect(page.get_by_label("Title")).to_have_value(unique)
    expect(page.get_by_label("Players, at most")).to_have_value("4")
    expect(page.get_by_label("German description")).to_have_value("Ein erfundenes Spiel für Tests.")
    expect(page.get_by_role("slider", name="Complexity")).to_have_attribute("aria-valuetext", "3")
    expect(page.get_by_label("Dice Rolling")).to_be_checked()
    # BGG's cover for it shows up once found; BGG is asked at most every few seconds (D97)
    cover = page.locator("img[data-bgg-cover]")
    expect(cover).to_be_visible(timeout=20000)
    expect(page.get_by_text("Looking for a cover…")).to_have_count(0)
    assert cover.evaluate("image => image.decode().then(() => image.naturalWidth)") == 300
    page.check_width()
    page.get_by_role("button", name="Save").click()

    expect(page.get_by_role("heading", name=unique)).to_be_visible()
    expect(page.locator(".tags li")).to_have_text(["Dice Rolling", "Fantasy"])
    credit = page.get_by_role("link", name="Data from theboardgamedb.com")
    expect(credit).to_have_attribute("href", f"https://theboardgamedb.com/games/e2e-{unique}")

    # The barcode is now known here, so the next scan finds the game at once
    page.goto("/admin/games/find")
    page.get_by_role("textbox", name="Barcode (EAN)").fill(barcode)
    page.get_by_role("button", name="Look up").first.click()
    expect(page.get_by_text("This barcode belongs to")).to_be_visible()
    page.get_by_role("link", name=unique).click()
    expect(page.get_by_role("heading", name=unique)).to_be_visible()


def test_a_found_game_already_in_the_collection_is_marked(page: Page, unique):
    log_in(page)
    page.goto(f"/admin/games/find?q={unique}")
    page.get_by_role("link", name=f"Add: {unique} – Sonderausgabe").click()
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name=unique)).to_be_visible()
    page.goto(f"/admin/games/find?q={unique}")
    expect(page.get_by_role("link", name="Already in the collection")).to_be_visible()


def test_admin_photographs_a_barcode(page: Page):
    from barcode_photo import barcode_photo

    barcode = new_barcode()
    log_in(page)
    page.goto("/admin/games/find")
    expect(page.get_by_role("button", name="Read the photo")).to_be_hidden()
    page.check_width()
    # Choosing the photo sends it at once; on a phone the camera opens instead
    page.get_by_label("Photograph the barcode").set_input_files(
        {"name": "barcode.jpg", "mimeType": "image/jpeg", "buffer": barcode_photo(barcode)}
    )
    expect(page.get_by_text("BGDB doesn't know this barcode yet")).to_be_visible()
    expect(page.get_by_label("Barcode (EAN)")).to_have_value(barcode)


def test_a_photo_without_a_barcode_is_explained(page: Page):
    from barcode_photo import plain_photo

    log_in(page)
    page.goto("/admin/games/find")
    page.get_by_label("Photograph the barcode").set_input_files(
        {"name": "box.jpg", "mimeType": "image/jpeg", "buffer": plain_photo()}
    )
    problem = page.get_by_role("alert")
    expect(problem).to_contain_text("No barcode could be read in the photo")
    expect(problem).to_be_focused()
    expect(page).to_have_title("Add a game – Casa Ludica")


def barcode_picture(code):
    """A sharp barcode as a PNG data URL, for the pretend camera."""
    import base64
    import io

    import zxingcpp
    from PIL import Image, ImageOps

    barcode = zxingcpp.create_barcode(code, zxingcpp.BarcodeFormat.EAN13).to_image(scale=3)
    view = memoryview(barcode)
    label = Image.frombytes("L", (view.shape[1], view.shape[0]), view.tobytes())
    data = io.BytesIO()
    ImageOps.expand(label, 30, "white").save(data, "PNG")
    return "data:image/png;base64," + base64.b64encode(data.getvalue()).decode()


# The camera is replaced by a canvas: grey, with the barcode if one is given, or a refusal
PRETEND_CAMERA = """
(() => {
  const answer = %s;
  const slow = %s;
  globalThis.pretendStreams = [];
  const devices = navigator.mediaDevices ?? {};
  if (!navigator.mediaDevices) Object.defineProperty(navigator, "mediaDevices", { value: devices });
  // WebKit ignores a plain assignment, so the method is defined where the browser keeps it
  const owner = globalThis.MediaDevices?.prototype ?? devices;
  Object.defineProperty(owner, "getUserMedia", { configurable: true, value: async () => {
    if (slow) await new Promise((done) => setTimeout(done, slow));
    if (answer === "refuse") throw new DOMException("No", "NotAllowedError");
    const canvas = document.createElement("canvas");
    canvas.width = 640;
    canvas.height = 480;
    const context = canvas.getContext("2d");
    const picture = answer ? new Image() : null;
    if (picture) {
      picture.src = answer;
      await picture.decode();
    }
    const paint = () => {
      context.fillStyle = "#bbb";
      context.fillRect(0, 0, 640, 480);
      const [left, top] = picture ? [(640 - picture.width) / 2, (480 - picture.height) / 2] : [];
      if (picture) context.drawImage(picture, left, top);
    };
    paint();
    setInterval(paint, 100);
    const stream = canvas.captureStream(10);
    pretendStreams.push(stream);
    return stream;
  } });
})();
"""


def pretend_camera(page, answer, slow=0):
    """slow: milliseconds the camera takes to open."""
    page.add_init_script(PRETEND_CAMERA % (json.dumps(answer), slow))


def cameras_running(page):
    return page.evaluate(
        "pretendStreams.flatMap(s => s.getTracks()).filter(t => t.readyState !== 'ended').length"
    )


def test_admin_scans_a_barcode_live(page: Page):
    barcode = new_barcode()
    pretend_camera(page, barcode_picture(barcode))
    # Everything, the reader included, comes from the app; any other address fails the test
    page.route(re.compile(r"^(?!https?://127\.0\.0\.1[:/]).*"), lambda route: route.abort())
    log_in(page)
    page.goto("/admin/games/find")
    page.get_by_role("button", name="Scan the barcode with the camera").click()
    expect(page).to_have_url(re.compile(rf"/admin/games/find\?ean={barcode}$"), timeout=15000)
    expect(page.get_by_text("BGDB doesn't know this barcode yet")).to_be_visible()
    expect(page.get_by_label("Barcode (EAN)")).to_have_value(barcode)


def test_the_camera_can_be_closed(page: Page):
    pretend_camera(page, None)
    log_in(page)
    page.goto("/admin/games/find")
    start = page.get_by_role("button", name="Scan the barcode with the camera")
    start.click()
    expect(page.get_by_text("Hold the barcode in view")).to_be_visible(timeout=15000)
    expect(start).to_be_hidden()
    page.check_width()
    page.get_by_role("button", name="Close the camera").click()
    expect(start).to_be_visible()
    expect(start).to_be_focused()
    assert page.locator("video").evaluate("video => video.srcObject") is None
    assert cameras_running(page) == 0


def test_closing_the_camera_while_it_opens_switches_it_off(page: Page):
    pretend_camera(page, None, slow=1500)
    log_in(page)
    page.goto("/admin/games/find")
    page.get_by_role("button", name="Scan the barcode with the camera").click()
    close = page.get_by_role("button", name="Close the camera")
    expect(close).to_be_focused()
    close.click()
    page.wait_for_function("pretendStreams.length === 1")
    assert cameras_running(page) == 0
    expect(page.get_by_role("alert")).to_be_hidden()
    expect(page.get_by_role("button", name="Scan the barcode with the camera")).to_be_visible()


def test_a_refused_camera_leaves_the_photo(page: Page):
    pretend_camera(page, "refuse")
    log_in(page)
    page.goto("/admin/games/find")
    page.get_by_role("button", name="Scan the barcode with the camera").click()
    problem = page.get_by_role("alert")
    expect(problem).to_contain_text("Camera access was not allowed")
    expect(problem).to_be_focused()
    expect(page.get_by_text("Photograph the barcode", exact=True)).to_be_visible()
