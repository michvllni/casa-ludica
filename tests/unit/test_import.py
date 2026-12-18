from html import unescape
from html.parser import HTMLParser

from bgdb_sample import CASTLE_ID, EAN, TOWER_ID, UNKNOWN_EAN
from test_bgdb import FakeBgdb

from casa_ludica import bgdb


def use_fake_bgdb(app, fake=None):
    fake = fake or FakeBgdb()
    app.state.bgdb = bgdb.Client("https://bgdb.test/v1", opener=fake)
    return fake


class _Form(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = {"tag": []}
        self._textarea = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        name = attrs.get("name")
        if tag == "textarea":
            self._textarea = name
            self.values[name] = ""
        elif tag == "input" and name and attrs.get("type") not in ("file", "checkbox"):
            self.values[name] = attrs.get("value") or ""
        elif tag == "input" and name == "tag" and "checked" in attrs:
            self.values["tag"].append(attrs["value"])
        elif tag == "option" and "selected" in attrs:
            self.values.setdefault("base_game_id", attrs["value"])

    def handle_endtag(self, tag):
        if tag == "textarea":
            self._textarea = None

    def handle_data(self, data):
        if self._textarea:
            self.values[self._textarea] += data


def form_values(page):
    """The game form's fields and ticked boxes, as a browser would send them."""
    form = page[page.index('enctype="multipart/form-data"') :]
    parser = _Form()
    parser.feed(form[: form.index("</form>")])
    return {key: value for key, value in parser.values.items() if key != "next"}


def add_castle(admin, app, ean=""):
    use_fake_bgdb(app)
    page = admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}&ean={ean}").text
    response = admin.post("/admin/games", data=form_values(page), follow_redirects=False)
    assert response.status_code == 303, response.text
    return int(response.headers["location"].rsplit("/", 1)[1])


def test_title_search_lists_games(admin, app):
    use_fake_bgdb(app)
    page = admin.get("/admin/games/find", params={"q": "castle"}).text
    assert "Burgbauer – Jubiläumsausgabe" in page
    assert f"/admin/games/new?bgdb_id={CASTLE_ID}" in page
    assert "Expansion" in page
    assert "Data from theboardgamedb.com" in page
    assert "47 of 50 BGDB game lookups left this week" in page


def test_the_form_is_filled_in_from_bgdb(admin, app):
    use_fake_bgdb(app)
    page = admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text
    values = form_values(page)
    assert values["title"] == "Castle Builders"  # the plain name, not one edition's
    assert '<option value="Burgbauer">' in page
    assert (values["min_players"], values["max_players"]) == ("2", "5")
    assert (values["min_minutes"], values["max_minutes"], values["min_age"]) == ("45", "90", "10")
    assert values["description_de"] == "Baut gemeinsam eine Burg."
    assert values["description_en"] == "Build a castle together."
    assert values["tag"]  # Dice Rolling is one of the tags that come with the app
    assert values["new_tags"].splitlines() == ["Castle Stacking", "Medieval"]
    assert values["category_tags"] == "Medieval"
    assert "2.0" in {v for k, v in values.items() if k.startswith("trait-")}  # complexity 2.2
    assert "Filled in from BGDB" in page


def test_saving_keeps_the_source_tags_and_barcode(admin, app):
    game_id = add_castle(admin, app, ean=EAN)
    page = admin.get(f"/games/{game_id}").text
    assert "Castle Builders" in page
    assert "https://theboardgamedb.com/games/castle-builders" in page
    assert "Castle Stacking" in page and "Medieval" in page
    tags = admin.get("/admin/tags").text
    assert "Medieval" in tags
    # The barcode now finds the game without asking BGDB
    fake = use_fake_bgdb(app)
    found = admin.get("/admin/games/find", params={"ean": EAN}).text
    assert "This barcode belongs to" in found and f"/games/{game_id}" in found
    assert fake.requests == []


def test_new_tags_get_their_kind(admin, app):
    from casa_ludica import db

    add_castle(admin, app)
    with db.connect(app.state.database) as connection:
        kinds = dict(connection.execute("SELECT name, kind FROM tags").fetchall())
    assert kinds["Medieval"] == "category"
    assert kinds["Castle Stacking"] == "mechanic"


def test_an_expansion_finds_its_base_game(admin, app):
    base_id = add_castle(admin, app)
    values = form_values(admin.get(f"/admin/games/new?bgdb_id={TOWER_ID}").text)
    page = admin.get(f"/admin/games/new?bgdb_id={TOWER_ID}").text
    assert f'<option value="{base_id}" selected>' in page
    assert values["description_en"] == "Adds a tower."
    assert values["description_de"] == ""
    # Only one complexity vote: too few to fill in the level
    assert not any(v not in ("0", "") for k, v in values.items() if k.startswith("trait-"))


def test_games_in_the_collection_are_marked(admin, app):
    game_id = add_castle(admin, app)
    page = admin.get("/admin/games/find", params={"q": "castle"}).text
    assert f'<a href="/games/{game_id}">Already in the collection</a>' in page


def test_an_unknown_barcode_is_kept_for_the_title_search(admin, app):
    use_fake_bgdb(app)
    page = unescape(admin.get("/admin/games/find", params={"ean": UNKNOWN_EAN}).text)
    assert "BGDB doesn't know this barcode yet" in page
    assert f'name="ean" value="{UNKNOWN_EAN}"' in page
    page = admin.get("/admin/games/find", params={"q": "castle", "ean": UNKNOWN_EAN}).text
    assert f"bgdb_id={CASTLE_ID}&amp;ean={UNKNOWN_EAN}" in page


def test_a_barcode_can_be_given_to_a_game_in_the_collection(admin, app):
    game_id = add_castle(admin, app)
    admin.post("/admin/barcodes", data={"ean": UNKNOWN_EAN, "game_id": str(game_id)})
    fake = use_fake_bgdb(app)
    page = admin.get("/admin/games/find", params={"ean": UNKNOWN_EAN}).text
    assert f"/games/{game_id}" in page and fake.requests == []
    # It can be removed again in the game's form
    form = admin.get(f"/admin/games/{game_id}").text
    assert f'name="remove_barcode" value="{UNKNOWN_EAN}"' in form
    values = form_values(form) | {"remove_barcode": UNKNOWN_EAN}
    admin.post(f"/admin/games/{game_id}", data=values)
    assert (
        "This barcode belongs to"
        not in admin.get("/admin/games/find", params={"ean": UNKNOWN_EAN}).text
    )


def test_a_wrong_barcode_is_explained(admin, app):
    fake = use_fake_bgdb(app)
    page = unescape(admin.get("/admin/games/find", params={"ean": "4006000000009"}).text)
    assert "That isn't a valid barcode" in page and fake.requests == []


def test_limits_are_explained(admin, app):
    use_fake_bgdb(app, FakeBgdb(status=429, retry_after=3 * 86400))
    page = unescape(admin.get("/admin/games/find", params={"q": "castle"}).text)
    assert "This week's BGDB game lookups are used up. Try again in 3 days" in page
    use_fake_bgdb(app, FakeBgdb(status=429, retry_after=30))
    page = admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text
    assert "Try again in 2 minutes" in page
    assert 'name="title" value=""' in page  # the empty form still works


def test_only_admins_can_search(device, app):
    fake = use_fake_bgdb(app)
    response = device().get("/admin/games/find?q=castle", follow_redirects=False)
    assert response.status_code == 303 and fake.requests == []
    assert (
        device()
        .post("/admin/barcodes", data={"ean": EAN, "game_id": "1"}, follow_redirects=False)
        .status_code
        == 303
    )


def test_editing_never_changes_the_source(admin, app):
    from casa_ludica import db

    game_id = add_castle(admin, app)
    values = form_values(admin.get(f"/admin/games/{game_id}").text)
    values |= {"bgdb_id": "other", "bgdb_slug": "other", "ean": UNKNOWN_EAN}
    admin.post(f"/admin/games/{game_id}", data=values)
    with db.connect(app.state.database) as connection:
        row = connection.execute("SELECT bgdb_id, bgdb_slug FROM games").fetchone()
        barcodes = connection.execute("SELECT count(*) FROM barcodes").fetchone()[0]
    assert tuple(row) == (CASTLE_ID, "castle-builders") and barcodes == 0
