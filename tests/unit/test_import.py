from contextlib import closing
from html import unescape
from html.parser import HTMLParser

from bgdb_sample import CASTLE_ID, EAN, TOWER_ID, UNKNOWN_EAN
from test_bgdb import FakeBgdb

from casa_ludica import bgdb, db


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
    assert 'name="title" id="field-title" value=""' in page  # the empty form still works


def test_only_admins_can_search_or_save_barcodes(admin, device, app):
    game_id = add_castle(admin, app)
    fake = use_fake_bgdb(app)
    visitor = device()
    for path in ("/admin/games/find?q=castle", f"/admin/games/new?bgdb_id={CASTLE_ID}"):
        response = visitor.get(path, follow_redirects=False)
        assert (response.status_code, response.headers["location"]) == (303, "/admin")
    response = visitor.post(
        "/admin/barcodes",
        data={"ean": UNKNOWN_EAN, "game_id": str(game_id)},
        follow_redirects=False,
    )
    assert response.headers["location"] == "/admin"
    assert fake.requests == []
    with db.connect(app.state.database) as connection:
        assert connection.execute("SELECT count(*) FROM barcodes").fetchone()[0] == 0


def test_a_barcode_stays_with_the_game_that_has_it(admin, app):
    first = add_castle(admin, app, ean=EAN)
    values = form_values(admin.get(f"/admin/games/new?bgdb_id={TOWER_ID}&ean={EAN}").text)
    second = admin.post("/admin/games", data=values, follow_redirects=False)
    assert second.status_code == 303
    admin.post("/admin/barcodes", data={"ean": EAN, "game_id": "999"})
    with db.connect(app.state.database) as connection:
        rows = connection.execute("SELECT ean, game_id FROM barcodes").fetchall()
    assert [tuple(row) for row in rows] == [(EAN, first)]


def test_a_game_already_imported_is_pointed_out(admin, app):
    game_id = add_castle(admin, app)
    page = admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text
    assert "This game is already in the collection" in page and f"/games/{game_id}" in page


def test_games_without_a_source_show_no_credit(admin, app):
    values = form_values(admin.get("/admin/games/new").text)
    values |= {"title": "Own game", "min_players": "2", "max_players": "4"}
    values |= {"min_minutes": "10", "max_minutes": "20"}
    response = admin.post("/admin/games", data=values, follow_redirects=False)
    page = admin.get(response.headers["location"]).text
    # Only the footer names BGDB, as on every page
    assert "Own game" in page and "Data from theboardgamedb.com" not in page


def test_an_unusable_link_name_keeps_the_source_and_credit(admin, app):
    use_fake_bgdb(app)
    values = form_values(admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text)
    values["bgdb_slug"] = "../bad"
    response = admin.post("/admin/games", data=values, follow_redirects=False)
    page = admin.get(response.headers["location"]).text
    assert '<a href="https://theboardgamedb.com" ' in page
    with db.connect(app.state.database) as connection:
        row = connection.execute("SELECT bgdb_id, bgdb_slug FROM games").fetchone()
    assert tuple(row) == (CASTLE_ID, None)


def test_odd_game_data_still_gives_a_form(admin, app):
    from casa_ludica import importer

    odd = {
        "id": "x",
        "name": "Odd\u200bGame",
        "names": [3, {"name": None}, {"name": "Odd Game", "language": "de"}],
        "players": [2],
        "playtime": "long",
        "credits": {"mechanics": "Dice", "categories": [None, {"name": "Ok"}]},
        "complexity": {"average": 10**400, "votes": 9},
        "description": ["not", "text"],
        "relations": None,
        "kind": "expansion",
        "translated": True,
        "original": "x",
    }
    with db.connect(app.state.database) as connection:
        imported = importer.from_bgdb(connection, odd)
    assert imported.values["title"] == "Odd Game"
    assert imported.new_tags == ["Ok"] and imported.strengths == {}
    assert imported.values["min_players"] == "" and imported.values["base_game_id"] == ""
    assert imported.values["description_de"] == ""


def test_editing_never_changes_the_source(admin, app):
    game_id = add_castle(admin, app)
    values = form_values(admin.get(f"/admin/games/{game_id}").text)
    values |= {"bgdb_id": "other", "bgdb_slug": "other", "ean": UNKNOWN_EAN}
    admin.post(f"/admin/games/{game_id}", data=values)
    with db.connect(app.state.database) as connection:
        row = connection.execute("SELECT bgdb_id, bgdb_slug FROM games").fetchone()
        barcodes = connection.execute("SELECT count(*) FROM barcodes").fetchone()[0]
    assert tuple(row) == (CASTLE_ID, "castle-builders") and barcodes == 0


def test_bgdbs_odd_tag_names_arrive_as_bggs(app):
    """Lower-case doubles and cut-off names become the BGG tag they mean, or nothing (D93)."""
    from casa_ludica import importer

    game = {
        "name": "Odd Tags",
        "credits": {
            "mechanics": [
                {"name": "Dice"},
                {"name": "Dice  Rolling"},
                {"name": "Roll-and-Move Game"},
            ],
            "categories": [
                {"name": "cooperative board game"},
                {"name": "Polic"},
                {"name": "Mystery / Cri"},
                {"name": "Party"},
                {"name": "Medieval"},
            ],
        },
    }
    with closing(db.connect(app.state.database)) as connection:
        # As on a fresh database: the BGG tags they mean don't exist yet
        connection.execute(
            "DELETE FROM tags WHERE name IN ('Cooperative Game', 'Party Game', 'Murder/Mystery',"
            " 'Roll / Spin and Move')"
        )
        imported = importer.from_bgdb(connection, game)
        names = {
            row["name"]
            for row in connection.execute("SELECT id, name FROM tags")
            if row["id"] in imported.chosen_tags
        } | set(imported.new_tags)
    assert names == {
        "Dice Rolling",
        "Roll / Spin and Move",
        "Cooperative Game",
        "Murder/Mystery",
        "Party Game",
        "Medieval",
    }
    assert len(imported.new_tags) == len(set(imported.new_tags))
    # New tags get BGG's kind for the name they arrive as, not BGDB's section
    assert set(imported.category_tags) == {"Murder/Mystery", "Party Game", "Medieval"}
    assert {"Cooperative Game", "Roll / Spin and Move"} <= set(imported.new_tags)
