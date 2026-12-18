"""Barcodes through GameUPC first, BGDB second (D89). No test talks to the real GameUPC."""

import http.client
import json
import re
import sqlite3
import urllib.error
import urllib.parse
from contextlib import closing
from email.message import Message

import pytest
from bgdb_sample import EAN
from bgg_sample import CASTLE_BGG_ID
from test_bgdb import FakeBgdb
from test_bgg import FakeBgg, Response
from test_bgg import client as bgg_client
from test_import import form_values, use_fake_bgdb

from casa_ludica import bgg, bgg_data, db, gameupc, matches

KEY = "upc-key-12345"
UPC_EAN = "4002051690359"  # GameUPC suggests games for it; BGDB doesn't know it
WINGS = 266192
PICTURE = "https://cf.geekdo-images.com/wings/pic.jpg"
SMALL = "https://cf.geekdo-images.com/wings/small.jpg"

SUGGESTIONS = {
    "upc": UPC_EAN,
    "bgg_info_status": "choose_from_bgg_info_or_search",
    "bgg_info": [
        {
            "id": WINGS,
            "name": "Wingspan",
            "published": "2019",
            "thumbnail_url": SMALL,
            "image_url": PICTURE,
            "confidence": 66.4,
        },
        {"id": WINGS, "name": "Wingspan again"},  # the same game twice is shown once
        {"id": 300580, "name": "Wingspan: Oceania", "confidence": 140},
        {"id": "7", "name": "Not a number id"},
        {"id": 8, "name": ""},
        {"id": 9, "name": "Elsewhere", "thumbnail_url": "https://evil.example/x.jpg"},
    ],
}


class FakeGameUpc:
    """Answers like GameUPC's production API; remembers what was asked."""

    def __init__(self, status=None, answers=None):
        self.requests = []
        self.status = status
        self.answers = answers or {
            UPC_EAN: SUGGESTIONS,
            EAN: {
                "bgg_info_status": "verified",
                "bgg_info": [{"id": 13, "name": "Castle Builders", "image_url": PICTURE}],
            },
        }

    def __call__(self, request, timeout):
        self.requests.append(request)
        if self.status:
            raise urllib.error.HTTPError(request.full_url, self.status, "no", Message(), None)
        url = urllib.parse.urlsplit(request.full_url)
        assert url.path.startswith("/v1/upc/")
        ean = url.path.split("/")[3]
        if request.get_method() == "POST":
            return Response(b'{"status": "ok"}', "application/json")
        body = self.answers.get(ean, {"bgg_info_status": "choose_from_bgg_info_or_search"})
        return Response(json.dumps(body).encode(), "application/json")

    def asked(self, method="GET"):
        return [r for r in self.requests if r.get_method() == method]


class Clock:
    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def upc_client(fake=None, token=KEY, clock=None):
    clock = clock or Clock()
    return gameupc.Client(
        "https://gameupc.test/v1",
        token,
        opener=fake or FakeGameUpc(),
        clock=clock,
        sleep=clock.sleep,
    )


# --- Client ----------------------------------------------------------------------------------


def test_only_the_production_database_is_used():
    assert gameupc.API == "https://api.gameupc.com/v1"
    source = gameupc.__file__
    with open(source, encoding="utf-8") as file:
        assert "test_test" not in file.read()


def test_without_a_key_the_client_is_off(monkeypatch):
    monkeypatch.delenv("CASA_LUDICA_GAMEUPC_TOKEN", raising=False)
    monkeypatch.delenv("CASA_LUDICA_GAMEUPC_TOKEN_FILE", raising=False)
    assert gameupc.configured_token() is None
    fake = FakeGameUpc()
    client = upc_client(fake, token=None)
    assert not client.enabled
    with pytest.raises(gameupc.GameUpcError):
        client.lookup(UPC_EAN)
    assert fake.requests == []


def test_the_key_comes_from_a_file_or_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("CASA_LUDICA_GAMEUPC_TOKEN", "from-env-123")
    monkeypatch.delenv("CASA_LUDICA_GAMEUPC_TOKEN_FILE", raising=False)
    assert gameupc.configured_token() == "from-env-123"
    secret = tmp_path / "key"
    secret.write_text("from-file-456\n")
    monkeypatch.setenv("CASA_LUDICA_GAMEUPC_TOKEN_FILE", str(secret))
    assert gameupc.configured_token() == "from-file-456"


def test_suggestions_are_read_carefully():
    fake = FakeGameUpc()
    found = upc_client(fake).lookup(UPC_EAN)
    assert not found.verified
    assert [(s.bgg_id, s.name) for s in found.suggestions] == [
        (WINGS, "Wingspan"),
        (300580, "Wingspan: Oceania"),
        (9, "Elsewhere"),
    ]
    wings, oceania, _ = found.suggestions
    assert (wings.year, wings.confidence) == (2019, 66)
    assert oceania.confidence == 100
    # GameUPC's links to BGG's pictures are not kept: covers come from BGG's API (D91)
    assert not hasattr(wings, "thumbnail") and not hasattr(wings, "image")
    request = fake.requests[0]
    assert request.full_url == f"https://gameupc.test/v1/upc/{UPC_EAN}?search_mode=quality"
    assert request.get_header("X-api-key") == KEY


def test_a_verified_match_is_the_only_suggestion():
    found = upc_client().lookup(EAN)
    assert found.verified and [s.bgg_id for s in found.suggestions] == [13]


def test_answers_are_kept_and_requests_spaced_out():
    fake, clock = FakeGameUpc(), Clock()
    client = upc_client(fake, clock=clock)
    client.lookup(UPC_EAN)
    client.lookup(UPC_EAN)
    assert len(fake.requests) == 1 and client.kept(UPC_EAN)
    client.lookup(EAN)
    assert clock.slept == [gameupc.SPACING]
    clock.now += gameupc.KEEP_SECONDS + 1
    assert client.kept(UPC_EAN) is None


@pytest.mark.parametrize("status, kind", [(429, "limit"), (403, "refused"), (500, "unavailable")])
def test_failures_are_named(status, kind):
    with pytest.raises(gameupc.GameUpcError) as caught:
        upc_client(FakeGameUpc(status=status)).lookup(UPC_EAN)
    assert caught.value.kind == kind


def test_an_answer_that_isnt_json_fails():
    def opener(request, timeout):
        return Response(b"<html>", "text/html")

    with pytest.raises(gameupc.GameUpcError):
        upc_client(opener).lookup(UPC_EAN)


def test_a_vote_names_the_app_but_not_the_key():
    fake = FakeGameUpc()
    client = upc_client(fake)
    client.lookup(UPC_EAN)
    voter = matches.voter_id(KEY)
    client.vote(UPC_EAN, WINGS, voter)
    vote = fake.asked("POST")[0]
    assert vote.full_url == f"https://gameupc.test/v1/upc/{UPC_EAN}/bgg_id/{WINGS}"
    assert json.loads(vote.data) == {"user_id": voter}
    assert voter == matches.voter_id(KEY) and KEY not in voter and len(voter) >= 8
    assert client.kept(UPC_EAN) is None  # asked again next time, to see the vote


# --- Pages -----------------------------------------------------------------------------------


@pytest.fixture
def upc(app):
    """GameUPC with a key and BGG without one, both faked; slow work done at once."""
    fake = FakeGameUpc()
    app.state.gameupc = upc_client(fake)
    app.state.run_later = lambda work: work()
    app.state.bgg_fake = FakeBgg()
    app.state.bgg = bgg_client(app.state.bgg_fake, token=None)
    return fake


@pytest.fixture
def store(app):
    with closing(db.connect(app.state.database)) as database:
        yield database


def new_game(admin, **fields):
    values = {"min_players": 2, "max_players": 4, "min_minutes": 30, "max_minutes": 45}
    return admin.post("/admin/games", data={**values, **fields})


def test_gameupc_comes_first_and_bgdb_is_not_asked(app, admin, upc):
    bgdb = use_fake_bgdb(app, FakeBgdb())
    page = admin.get("/admin/games/find", params={"ean": UPC_EAN}).text
    assert "Suggestions from GameUPC" in page and "66% sure" in page
    assert "cf.geekdo-images.com" not in page and "upc-thumb" not in page
    assert f"/admin/games/find?q=Wingspan&amp;ean={UPC_EAN}&amp;bgg={WINGS}" in page
    assert "Barcode matches from" in page
    assert bgdb.requests == []


def test_bgdb_is_the_fallback(app, admin, upc):
    bgdb = use_fake_bgdb(app, FakeBgdb())
    upc.answers = {}
    page = admin.get("/admin/games/find", params={"ean": EAN}).text
    assert "Castle Builders" in page and "Suggestions from GameUPC" not in page
    assert len(bgdb.requests) == 1


def test_a_refused_key_falls_back_and_says_so(app, admin, upc):
    use_fake_bgdb(app, FakeBgdb())
    upc.status = 403
    page = admin.get("/admin/games/find", params={"ean": EAN}).text
    assert "GameUPC refused the key" in page and "Castle Builders" in page


def test_without_a_key_gameupc_is_never_asked(app, admin):
    bgdb = use_fake_bgdb(app, FakeBgdb())
    fake = FakeGameUpc()
    app.state.gameupc = upc_client(fake, token=None)
    page = admin.get("/admin/games/find", params={"ean": EAN}).text
    assert "Castle Builders" in page and fake.requests == [] and len(bgdb.requests) == 1


def test_a_chosen_suggestion_becomes_a_game_with_its_match(app, admin, upc, store, device):
    use_fake_bgdb(app, FakeBgdb())
    admin.get("/admin/games/find", params={"ean": UPC_EAN})
    chosen = admin.get(
        "/admin/games/find", params={"q": "Castle", "ean": UPC_EAN, "bgg": WINGS}
    ).text
    assert "Chosen: Wingspan." in chosen
    assert f"ean={UPC_EAN}&amp;bgg={WINGS}" in chosen  # the BGDB entries carry the choice
    by_hand = re.search(r'href="(/admin/games/new\?ean=[^"]+)"', chosen).group(1)
    form = admin.get(by_hand.replace("&amp;", "&"))
    values = form_values(form.text)
    assert values["upc_bgg_id"] == str(WINGS) and values["title"] == "Wingspan"

    saved = new_game(admin, title="Wingspan", ean=UPC_EAN, upc_bgg_id=str(WINGS))
    game_id = int(saved.url.path.rsplit("/", 1)[1])
    match = store.execute("SELECT * FROM upc_matches WHERE game_id = ?", (game_id,)).fetchone()
    assert (match["bgg_id"], match["ean"]) == (WINGS, UPC_EAN)
    assert len(upc.asked("POST")) == 1  # the choice is a vote for GameUPC
    # No pictures from GameUPC's suggestion; without a BGG key nothing is asked of BGG (D91)
    assert app.state.bgg_fake.requests == []
    assert not (app.state.covers / "bgg").exists()
    form = admin.get(f"/admin/games/{game_id}").text
    assert f"boardgamegeek.com/boardgame/{WINGS}" in form
    assert "With a BGG key, it can be linked here in one click" in form
    assert "Barcodes powered by" in device().get("/games").text
    # The next scan of the barcode finds the game in the collection
    assert "Wingspan" in admin.get("/admin/games/find", params={"ean": UPC_EAN}).text


def test_with_a_bgg_key_the_match_links_the_game_through_bggs_api(app, admin, upc, store, device):
    upc.answers[EAN] = {
        "bgg_info_status": "verified",
        "bgg_info": [{"id": CASTLE_BGG_ID, "name": "Castle Builders"}],
    }
    app.state.bgg = bgg_client(app.state.bgg_fake)
    form = admin.get("/admin/games/new", params={"ean": EAN, "bgg": CASTLE_BGG_ID}).text
    assert "After saving, the game is linked to this BoardGameGeek game" in form
    saved = new_game(admin, title="Castle", ean=EAN, upc_bgg_id=str(CASTLE_BGG_ID))
    game_id = int(saved.url.path.rsplit("/", 1)[1])
    link = store.execute("SELECT * FROM bgg_games WHERE game_id = ?", (game_id,)).fetchone()
    assert link["bgg_id"] == CASTLE_BGG_ID and (app.state.covers / link["cover"]).is_file()
    assert any("/thing" in r.full_url for r in app.state.bgg_fake.requests)
    assert f'src="/covers/{link["cover"]}"' in device().get(f"/games/{game_id}").text
    assert "GameUPC matched the barcode" not in admin.get(f"/admin/games/{game_id}").text


def test_a_choice_gameupc_didnt_offer_is_not_kept(app, admin, upc, store):
    saved = new_game(admin, title="Mystery", ean=UPC_EAN, upc_bgg_id="424242")
    assert saved.status_code == 200
    assert store.execute("SELECT count(*) FROM upc_matches").fetchone()[0] == 0
    assert upc.asked("POST") == []


def test_a_barcode_saved_for_a_game_in_the_collection_keeps_the_match(app, admin, upc, store):
    saved = new_game(admin, title="Flügelschlag")
    game_id = int(saved.url.path.rsplit("/", 1)[1])
    admin.get("/admin/games/find", params={"ean": UPC_EAN})
    admin.post("/admin/barcodes", data={"ean": UPC_EAN, "game_id": game_id, "bgg": WINGS})
    match = store.execute("SELECT bgg_id FROM upc_matches WHERE game_id = ?", (game_id,))
    assert match.fetchone()["bgg_id"] == WINGS
    # Now GameUPC's suggestion is recognised as a game in the collection
    store.execute("DELETE FROM barcodes")
    store.commit()
    page = admin.get("/admin/games/find", params={"ean": UPC_EAN}).text
    assert f'href="/games/{game_id}">Already in the collection' in page


def test_deleting_the_game_or_all_bgg_data_removes_the_match(app, admin, upc, store):
    first = new_game(admin, title="Wingspan", ean=UPC_EAN, upc_bgg_id=str(WINGS))
    first_id = int(first.url.path.rsplit("/", 1)[1])
    assert store.execute("SELECT count(*) FROM upc_matches").fetchone()[0] == 1
    admin.post(f"/admin/games/{first_id}/delete")
    assert store.execute("SELECT count(*) FROM upc_matches").fetchone()[0] == 0

    second = new_game(admin, title="Castle", ean=EAN, upc_bgg_id="13")
    assert second.status_code == 200
    assert store.execute("SELECT count(*) FROM upc_matches").fetchone()[0] == 1
    backups = app.state.database.parent / "backups"
    backups.mkdir(exist_ok=True)
    with closing(sqlite3.connect(backups / "casa-ludica-2026-01-01.db")) as copy:
        store.backup(copy)
        assert copy.execute("SELECT count(*) FROM upc_matches").fetchone()[0] == 1
    bgg_data.delete_all(store, app.state.covers, backups)
    assert store.execute("SELECT count(*) FROM upc_matches").fetchone()[0] == 0
    with closing(sqlite3.connect(backups / "casa-ludica-2026-01-01.db")) as copy:
        assert copy.execute("SELECT count(*) FROM upc_matches").fetchone()[0] == 0


def test_pictures_from_0_7_0_are_removed_on_start(tmp_path):
    from casa_ludica.app import create_app

    covers = tmp_path / "covers" / "bgg"
    covers.mkdir(parents=True)
    (covers / "upc-1-abcd1234.jpg").write_bytes(b"x")
    (covers / "900001.jpg").write_bytes(b"x")
    create_app(tmp_path)
    assert sorted(p.name for p in covers.iterdir()) == ["900001.jpg"]


def test_the_key_can_be_saved_in_the_admin_area(app, admin):
    page = admin.get("/admin/tokens").text
    assert "GameUPC (barcodes)" in page and "public test key is not used" in page
    admin.post("/admin/tokens/gameupc", data={"token": KEY})
    assert app.state.gameupc.enabled and app.state.gameupc.token == KEY


def test_the_migration_keeps_saved_keys(tmp_path):
    path = tmp_path / "old.db"
    db.migrate(path, _until(20, tmp_path))
    with closing(sqlite3.connect(path)) as old:
        old.execute("INSERT INTO api_tokens (service, token) VALUES ('bgg', 'kept-key-123')")
        old.commit()
    db.migrate(path)
    with closing(db.connect(path)) as new:
        assert new.execute("SELECT token FROM api_tokens").fetchone()[0] == "kept-key-123"
        new.execute("INSERT INTO api_tokens (service, token) VALUES ('gameupc', 'upc-key-123')")


def test_matches_keep_only_the_bgg_id_after_0_7_0(tmp_path):
    path = tmp_path / "old.db"
    db.migrate(path, _until(21, tmp_path))
    with closing(sqlite3.connect(path)) as old:
        old.execute(
            "INSERT INTO games (id, title, min_players, max_players, min_minutes, max_minutes)"
            " VALUES (1, 'Wingspan', 1, 5, 40, 70)"
        )
        old.execute(
            "INSERT INTO upc_matches (game_id, bgg_id, ean, cover, thumbnail)"
            " VALUES (1, 266192, '4002051690359', 'bgg/upc-1-ab.jpg', NULL)"
        )
        old.commit()
    db.migrate(path)
    with closing(db.connect(path)) as new:
        row = new.execute("SELECT * FROM upc_matches").fetchone()
        assert dict(row) == {"game_id": 1, "bgg_id": 266192, "ean": "4002051690359"}


def _until(version, tmp_path):
    folder = tmp_path / "migrations"
    folder.mkdir()
    for migration in sorted(db.MIGRATIONS_DIR.glob("*.sql")):
        if int(migration.name[:4]) <= version:
            (folder / migration.name).write_text(migration.read_text())
    return folder


def test_the_keys_page_says_where_to_get_each_key(admin):
    page = admin.get("/admin/tokens").text
    assert "The address is at the very bottom of gameupc.com" in page
    assert "@" not in page.split("<main>")[1].split("</main>")[0]  # no email address shown
    assert 'href="https://boardgamegeek.com/applications"' in page
    assert 'href="https://theboardgamedb.com/account/api"' in page


def test_the_footer_credits_the_services_in_use(app, device):
    guest = device()
    page = guest.get("/games").text
    assert "Game data powered by" in page and "Barcodes powered by" not in page
    app.state.gameupc = upc_client()
    page = guest.get("/games").text
    assert 'Barcodes powered by <a href="https://gameupc.com"' in page


def test_odd_answers_never_break_the_lookup():
    def infinite(request, timeout):
        body = b'{"bgg_info": [{"id": 5, "name": "Endless", "confidence": Infinity}]}'
        return Response(body, "application/json")

    assert upc_client(infinite).lookup(UPC_EAN).suggestions[0].confidence is None

    def broken(request, timeout):
        raise http.client.IncompleteRead(b"")

    with pytest.raises(gameupc.GameUpcError):
        upc_client(broken).lookup(UPC_EAN)


def test_any_gameupc_failure_falls_back_to_bgdb(app, admin, upc):
    use_fake_bgdb(app, FakeBgdb())

    def fails(ean):
        raise RuntimeError("surprise")

    app.state.gameupc.lookup = fails
    page = admin.get("/admin/games/find", params={"ean": EAN})
    assert page.status_code == 200 and "Castle Builders" in page.text
    assert "BGDB was searched instead" in page.text


def test_the_choice_survives_a_restart(app, admin, upc):
    use_fake_bgdb(app, FakeBgdb())
    params = {"q": "Castle", "ean": UPC_EAN, "bgg": WINGS}
    assert "Chosen: Wingspan." in admin.get("/admin/games/find", params=params).text
    assert len(upc.asked()) == 1  # asked again, since nothing was kept


def test_a_barcode_another_game_owns_gets_no_match(app, admin, upc, store):
    first = new_game(admin, title="First", ean=UPC_EAN)
    assert first.status_code == 200
    second = new_game(admin, title="Wingspan", ean=UPC_EAN, upc_bgg_id=str(WINGS))
    assert second.status_code == 200
    assert store.execute("SELECT count(*) FROM upc_matches").fetchone()[0] == 0
    assert upc.asked("POST") == []


def _game_with_match(admin, store):
    saved = new_game(admin, title="Wingspan", ean=UPC_EAN, upc_bgg_id=str(WINGS))
    game_id = int(saved.url.path.rsplit("/", 1)[1])
    match = store.execute("SELECT * FROM upc_matches WHERE game_id = ?", (game_id,)).fetchone()
    assert match is not None
    return game_id, match


def _form(admin, game_id, **extra):
    values = form_values(admin.get(f"/admin/games/{game_id}").text)
    return admin.post(f"/admin/games/{game_id}", data={**values, **extra})


def test_a_wrong_match_can_be_removed(app, admin, upc, store):
    game_id, _ = _game_with_match(admin, store)
    assert "Wrong game: remove this match" in admin.get(f"/admin/games/{game_id}").text
    _form(admin, game_id, remove_upc_match="1")
    assert store.execute("SELECT count(*) FROM upc_matches").fetchone()[0] == 0
    assert store.execute("SELECT count(*) FROM barcodes").fetchone()[0] == 1  # stays


def test_removing_the_barcode_removes_its_match(app, admin, upc, store):
    game_id, _ = _game_with_match(admin, store)
    _form(admin, game_id, remove_barcode=UPC_EAN)
    assert store.execute("SELECT count(*) FROM upc_matches").fetchone()[0] == 0


def test_a_verified_match_searches_bgdb_by_its_name_at_once(app, admin, upc):
    bgdb = use_fake_bgdb(app, FakeBgdb())
    page = admin.get("/admin/games/find", params={"ean": EAN}).text
    assert "Chosen: Castle Builders." in page and "Suggestions from GameUPC" not in page
    asked = [urllib.parse.urlsplit(r.full_url) for r in bgdb.requests]
    assert [url.path for url in asked] == ["/v1/search"], asked
    assert dict(urllib.parse.parse_qsl(asked[0].query))["q"] == "Castle Builders"
    assert f"ean={EAN}&amp;bgg=13" in page  # adding from BGDB keeps the match


def test_a_verified_match_already_in_the_collection_is_shown_as_such(app, admin, upc, store):
    use_fake_bgdb(app, FakeBgdb())
    saved = new_game(admin, title="Castle")
    game_id = int(saved.url.path.rsplit("/", 1)[1])
    store.execute(
        "INSERT INTO upc_matches (game_id, bgg_id, ean) VALUES (?, 13, '0000000000000')",
        (game_id,),
    )
    store.commit()
    page = admin.get("/admin/games/find", params={"ean": EAN}).text
    assert f'href="/games/{game_id}">Already in the collection' in page
    assert "Chosen:" not in page


def _castle_match(upc, app):
    upc.answers[EAN] = {
        "bgg_info_status": "verified",
        "bgg_info": [{"id": CASTLE_BGG_ID, "name": "Castle Builders"}],
    }


def test_a_match_kept_without_a_bgg_key_is_linked_in_one_click_later(app, admin, upc, store):
    _castle_match(upc, app)
    saved = new_game(admin, title="Castle", ean=EAN, upc_bgg_id=str(CASTLE_BGG_ID))
    game_id = int(saved.url.path.rsplit("/", 1)[1])
    assert "it can be linked here in one click" in admin.get(f"/admin/games/{game_id}").text
    app.state.bgg = bgg_client(app.state.bgg_fake)  # the key arrives
    form = admin.get(f"/admin/games/{game_id}").text
    assert f"Link to this BGG game (#{CASTLE_BGG_ID})" in form
    admin.post(f"/admin/games/{game_id}/bgg", data={"bgg_id": CASTLE_BGG_ID})
    assert bgg_data.linked(store, game_id).bgg_id == CASTLE_BGG_ID


def test_a_bgg_game_another_game_holds_is_not_taken(app, admin, upc, store):
    _castle_match(upc, app)
    app.state.bgg = bgg_client(app.state.bgg_fake)
    first = new_game(admin, title="Castle")
    first_id = int(first.url.path.rsplit("/", 1)[1])
    admin.post(f"/admin/games/{first_id}/bgg", data={"bgg_id": CASTLE_BGG_ID})
    second = new_game(admin, title="Castle again", ean=EAN, upc_bgg_id=str(CASTLE_BGG_ID))
    second_id = int(second.url.path.rsplit("/", 1)[1])
    assert bgg_data.linked(store, first_id).bgg_id == CASTLE_BGG_ID
    assert bgg_data.linked(store, second_id) is None
    assert store.execute("SELECT game_id FROM upc_matches").fetchone()[0] == second_id
    assert len(upc.asked("POST")) == 1  # the vote still went out


def test_a_game_linked_by_hand_keeps_its_link(app, admin, upc, store):
    app.state.bgg = bgg_client(app.state.bgg_fake)
    saved = new_game(admin, title="Castle")
    game_id = int(saved.url.path.rsplit("/", 1)[1])
    admin.post(f"/admin/games/{game_id}/bgg", data={"bgg_id": CASTLE_BGG_ID})
    asked = len(app.state.bgg_fake.requests)
    admin.post("/admin/barcodes", data={"ean": EAN, "game_id": game_id, "bgg": 13})
    assert bgg_data.linked(store, game_id).bgg_id == CASTLE_BGG_ID
    assert len(app.state.bgg_fake.requests) == asked  # BGG wasn't asked again


def test_a_link_from_a_match_gone_meanwhile_stores_nothing(app, admin, upc, store):
    """E.g. "delete all BGG data" ran while BGG was being asked."""
    saved = new_game(admin, title="Castle")
    game_id = int(saved.url.path.rsplit("/", 1)[1])
    client = bgg_client(app.state.bgg_fake)
    with pytest.raises(bgg.BggError) as error:
        bgg_data.link(store, app.state.covers, client, game_id, CASTLE_BGG_ID, from_match=True)
    assert error.value.kind == "changed"
    assert bgg_data.linked(store, game_id) is None
    assert list((app.state.covers / "bgg").iterdir()) == []
