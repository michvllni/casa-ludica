import io
import re
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.parse
from contextlib import closing
from email.message import Message

import pytest
from bgg_sample import (
    CASTLE_BGG_ID,
    EMPTY_SEARCH,
    SEARCH,
    TOWER_BGG_ID,
    TOWER_THING,
    cover_jpeg,
    thing,
)

from casa_ludica import backups, bgg, bgg_data, db

TOKEN = "bgg-test-token"  # noqa: S105


class Response(io.BytesIO):
    def __init__(self, body, content_type="application/xml", status=200):
        super().__init__(body)
        self.headers = Message()
        self.headers["content-type"] = content_type
        self.status = status


class FakeBgg:
    """Answers like BGG's API and picture server from the sample data; remembers what was asked."""

    def __init__(self, status=None, retry_after=None, image=True, pictures_fail=False):
        self.requests = []
        self.status = status
        self.retry_after = retry_after
        self.image = image
        self.pictures_fail = pictures_fail

    def __call__(self, request, timeout):
        self.requests.append(request)
        url = urllib.parse.urlsplit(request.full_url)
        query = dict(urllib.parse.parse_qsl(url.query))
        if url.hostname == "cf.geekdo-images.com":
            if self.pictures_fail:
                raise urllib.error.HTTPError(request.full_url, 503, "busy", Message(), None)
            return Response(cover_jpeg(), "image/jpeg")
        if self.status in (429, 500, 404):
            message = Message()
            if self.retry_after:
                message["retry-after"] = str(self.retry_after)
            raise urllib.error.HTTPError(request.full_url, self.status, "no", message, None)
        if self.status == 202:
            return Response(b"", status=202)
        if url.path.endswith("/search"):
            found = "castle" in query["query"].casefold() or "burg" in query["query"].casefold()
            return Response((SEARCH if found else EMPTY_SEARCH).encode())
        if url.path.endswith("/thing"):
            body = {
                str(CASTLE_BGG_ID): thing(
                    "https://cf.geekdo-images.com/castle/pic1.jpg" if self.image else None
                ),
                str(TOWER_BGG_ID): TOWER_THING,
            }.get(query["id"], '<?xml version="1.0"?><items></items>')
            return Response(body.encode())
        raise AssertionError(url)


class Clock:
    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def client(fake=None, clock=None, token=TOKEN):
    clock = clock or Clock()
    return bgg.Client(
        "https://bgg.test/xmlapi2", token, opener=fake or FakeBgg(), clock=clock, sleep=clock.sleep
    )


# --- Reading BGG's answers --------------------------------------------------------------------


def test_reads_a_game_as_bgg_sent_it():
    game = bgg.read_game(thing())
    assert (game.id, game.name, game.year, game.expansion) == (
        CASTLE_BGG_ID,
        "Castle Builders",
        2001,
        False,
    )
    # BGG escapes twice; the second layer is decoded for display
    assert game.description == 'Build a castle together.\n\nPlayers take turns & "stack" walls.'
    assert game.image == "https://cf.geekdo-images.com/castle/pic1.jpg"
    assert game.thumbnail == "https://cf.geekdo-images.com/castle/thumb.jpg"
    assert (game.min_players, game.max_players, game.min_minutes, game.max_minutes) == (
        2,
        5,
        45,
        90,
    )
    assert game.min_age == 10
    assert (game.weight, game.weight_votes) == (2.2667, 45)
    # 3 and 4 have more "Best" votes than each other answer; "5+" is left out
    assert (game.best_players, game.best_players_votes) == ((3, 4), 120)
    # The second of the five answers got the most votes
    assert (game.language_level, game.language_votes) == (2, 30)
    assert {(t.id, t.name, t.kind) for t in game.tags} == {
        (1035, "Medieval", "category"),
        (2072, "Dice Rolling", "mechanic"),
        (9999, "Castle Stacking", "mechanic"),
    }
    assert game.expands == ()  # an outgoing expansion link: the tower expands the castle


def test_reads_an_expansion_and_its_base_game():
    game = bgg.read_game(TOWER_THING)
    assert game.expansion and game.expands == (CASTLE_BGG_ID,)
    # Zeros mean "not known" on BGG
    assert (game.min_minutes, game.min_age, game.weight, game.language_level) == (None,) * 4
    assert game.best_players == () and game.image is None


@pytest.mark.parametrize(
    "answer",
    [
        '<?xml version="1.0"?><items></items>',
        '<items><item type="rpgitem" id="5"><name value="X"/></item></items>',
        '<items><item type="boardgame" id="x"><name value="X"/></item></items>',
        '<items><item type="boardgame" id="5"></item></items>',
    ],
)
def test_answers_without_a_board_game_hold_none(answer):
    assert bgg.read_game(answer) is None


@pytest.mark.parametrize(
    "answer",
    [
        "not xml",
        # Entity tricks are refused, never expanded
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><items>&a;</items>',
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><items>&e;</items>',
    ],
)
def test_damaged_or_tricky_answers_are_refused(answer):
    with pytest.raises(bgg.BggError) as error:
        bgg.read_game(answer)
    assert error.value.kind == "unavailable"


def test_odd_numbers_are_ignored():
    answer = thing().replace('<averageweight value="2.2667"/>', '<averageweight value="nan"/>')
    answer = answer.replace('<minage value="10"/>', '<minage value="99999999999"/>')
    game = bgg.read_game(answer)
    assert game.weight is None and game.min_age is None


# --- The client -----------------------------------------------------------------------------


def test_searches_with_the_token_and_merges_repeated_games():
    fake = FakeBgg()
    hits = client(fake).search("  Castle   Builders ")
    assert [(h.id, h.name, h.year, h.expansion) for h in hits] == [
        (CASTLE_BGG_ID, "Castle Builders", 2001, False),
        (TOWER_BGG_ID, "Castle Builders: The Tower", 2003, True),
    ]
    request = fake.requests[0]
    assert request.get_header("Authorization") == f"Bearer {TOKEN}"
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(request.full_url).query))
    assert query == {"query": "Castle Builders", "type": "boardgame,boardgameexpansion"}


def test_search_results_are_kept_for_a_while():
    fake = FakeBgg()
    bgg_client = client(fake)
    bgg_client.search("castle")
    bgg_client.search("CASTLE")
    assert len(fake.requests) == 1


def test_requests_are_spaced_out():
    clock = Clock()
    bgg_client = client(clock=clock)
    bgg_client.search("castle one")
    bgg_client.search("castle two")
    bgg_client.game(CASTLE_BGG_ID)
    assert clock.slept == [bgg.SPACING, bgg.SPACING]


def test_without_a_token_nothing_is_asked():
    fake = FakeBgg()
    bgg_client = client(fake, token=None)
    assert not bgg_client.enabled
    with pytest.raises(bgg.BggError):
        bgg_client.search("castle")
    assert fake.requests == []


def test_a_refusal_over_the_limit_stops_requests_for_the_given_time():
    fake = FakeBgg(status=429, retry_after=120)
    clock = Clock()
    bgg_client = client(fake, clock)
    with pytest.raises(bgg.BggError) as first:
        bgg_client.search("castle")
    assert (first.value.kind, first.value.wait_seconds) == ("limit", 120)
    fake.status = None
    clock.now += 60
    with pytest.raises(bgg.BggError) as second:
        bgg_client.search("castle")
    assert second.value.kind == "limit" and len(fake.requests) == 1
    clock.now += 61
    assert bgg_client.search("castle")


@pytest.mark.parametrize(
    ("status", "kind"), [(202, "busy"), (500, "unavailable"), (404, "not_found")]
)
def test_other_answers_become_errors(status, kind):
    with pytest.raises(bgg.BggError) as error:
        client(FakeBgg(status=status)).game(CASTLE_BGG_ID)
    assert error.value.kind == kind


def test_a_game_must_be_the_one_asked_for():
    with pytest.raises(bgg.BggError) as error:
        client().game(123)
    assert error.value.kind == "not_found"


def test_covers_come_only_from_bggs_picture_server_and_without_the_token():
    fake = FakeBgg()
    bgg_client = client(fake)
    data, ending = bgg_client.image("https://cf.geekdo-images.com/castle/pic1.jpg")
    assert data == cover_jpeg() and ending == ".jpg"
    assert fake.requests[0].get_header("Authorization") is None
    for url in (
        "https://evil.test/a.jpg",
        "http://cf.geekdo-images.com/a.jpg",
        "file:///etc/passwd",
    ):
        with pytest.raises(bgg.BggError):
            bgg_client.image(url)
    assert len(fake.requests) == 1


def test_the_token_comes_from_a_file(tmp_path, monkeypatch):
    secret = tmp_path / "token"
    secret.write_text(f"{TOKEN}\n")
    monkeypatch.setenv("CASA_LUDICA_BGG_TOKEN_FILE", str(secret))
    assert bgg.configured_token() == TOKEN
    secret.write_text("")
    with pytest.raises(ValueError, match="empty"):
        bgg.configured_token()


# --- Storing, unlinking and deleting -----------------------------------------------------------


@pytest.fixture
def store(app):
    """The app's database with one game and the tags BGG names."""
    database = db.connect(app.state.database)
    with database:
        database.execute(
            "INSERT INTO games (id, title, min_players, max_players, min_minutes, max_minutes)"
            " VALUES (1, 'Burgbauer', 2, 5, 45, 90), (2, 'Something else', 1, 2, 10, 20)"
        )
        database.execute("INSERT OR IGNORE INTO tags (name, kind) VALUES ('Medieval', 'category')")
    yield database
    database.close()


def test_linking_stores_the_answer_and_cover_as_received(app, store):
    covers = app.state.covers
    bgg_data.link(store, covers, client(), 1, CASTLE_BGG_ID)
    row = store.execute("SELECT * FROM bgg_games").fetchone()
    assert (row["game_id"], row["bgg_id"], row["answer"]) == (1, CASTLE_BGG_ID, thing())
    assert (covers / row["cover"]).read_bytes() == cover_jpeg()
    assert row["cover"] == f"bgg/{CASTLE_BGG_ID}.jpg"
    assert row["thumbnail"] == f"bgg/{CASTLE_BGG_ID}-small.jpg"
    assert not list((covers / "bgg").glob("*.part"))
    # Our tags spelled like BGG's get BGG's ids; nothing else of ours changes
    ids = dict(store.execute("SELECT name, bgg_id FROM tags WHERE bgg_id IS NOT NULL").fetchall())
    assert ids == {"Medieval": 1035, "Dice Rolling": 2072}
    game = store.execute("SELECT * FROM games WHERE id = 1").fetchone()
    assert (game["title"], game["cover"], game["min_age"]) == ("Burgbauer", None, 0)
    linked = bgg_data.linked(store, 1)
    assert linked.bgg_id == CASTLE_BGG_ID and linked.game.name == "Castle Builders"


def test_linking_without_a_cover_still_stores_the_data(app, store):
    bgg_data.link(store, app.state.covers, client(FakeBgg(image=False)), 1, CASTLE_BGG_ID)
    row = store.execute("SELECT cover, thumbnail FROM bgg_games").fetchone()
    assert (row["cover"], row["thumbnail"]) == (None, "bgg/900001-small.jpg")


def test_an_update_keeps_the_pictures_when_bggs_picture_server_fails(app, store):
    covers = app.state.covers
    bgg_data.link(store, covers, client(), 1, CASTLE_BGG_ID)
    bgg_data.link(store, covers, client(FakeBgg(pictures_fail=True)), 1, CASTLE_BGG_ID)
    row = store.execute("SELECT cover, thumbnail FROM bgg_games").fetchone()
    assert row["cover"] and row["thumbnail"]
    assert (covers / row["cover"]).exists() and (covers / row["thumbnail"]).exists()


def test_a_bgg_game_taken_meanwhile_is_refused_and_leaves_no_files(app, store, monkeypatch):
    covers = app.state.covers
    bgg_data.link(store, covers, client(), 2, CASTLE_BGG_ID)
    before = sorted(p.name for p in (covers / "bgg").iterdir())
    # As if game 1's page had checked before game 2 was linked
    monkeypatch.setattr(bgg_data, "owner", lambda *_: None)
    with pytest.raises(bgg.BggError) as error:
        bgg_data.link(store, covers, client(), 1, CASTLE_BGG_ID)
    assert error.value.kind == "taken"
    assert sorted(p.name for p in (covers / "bgg").iterdir()) == before


def test_an_answer_that_isnt_text_is_refused():
    class Garbled(FakeBgg):
        def __call__(self, request, timeout):
            return Response(b"\xff\xfe<items/>")

    with pytest.raises(bgg.BggError) as error:
        client(Garbled()).game(CASTLE_BGG_ID)
    assert error.value.kind == "unavailable"


def test_redirects_are_not_followed():
    redirect = bgg._NoRedirects()
    assert redirect.redirect_request() is None


def test_a_failed_link_changes_nothing(app, store):
    with pytest.raises(bgg.BggError):
        bgg_data.link(store, app.state.covers, client(FakeBgg(status=500)), 1, CASTLE_BGG_ID)
    assert not bgg_data.in_use(store)


def test_linking_another_bgg_game_replaces_the_old_one(app, store):
    covers = app.state.covers
    bgg_client = client()
    bgg_data.link(store, covers, bgg_client, 1, CASTLE_BGG_ID)
    bgg_data.link(store, covers, bgg_client, 1, TOWER_BGG_ID)
    rows = store.execute("SELECT bgg_id, cover FROM bgg_games").fetchall()
    assert [tuple(row) for row in rows] == [(TOWER_BGG_ID, None)]
    assert not (covers / f"bgg/{CASTLE_BGG_ID}.jpg").exists()


def test_unlinking_removes_the_data_and_cover(app, store):
    covers = app.state.covers
    bgg_data.link(store, covers, client(), 1, CASTLE_BGG_ID)
    bgg_data.unlink(store, covers, 1)
    assert not bgg_data.in_use(store)
    assert list((covers / "bgg").iterdir()) == []


def test_one_command_deletes_everything_from_bgg(app, store, tmp_path):
    covers = app.state.covers
    bgg_data.link(store, covers, client(), 1, CASTLE_BGG_ID)
    bgg_data.link(store, covers, client(), 2, TOWER_BGG_ID)
    (covers / "bgg" / "left-over.part").write_bytes(b"x")
    (covers / "bgg" / "folder").mkdir()
    # Yesterday's backup holds BGG data too
    backups.back_up(app.state.database)
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "casa_ludica.bgg_data", "delete-all"],
        env={"CASA_LUDICA_DATA": str(tmp_path), "PATH": ""},
        capture_output=True,
        text=True,
        check=True,
    )
    assert "of 2 games" in result.stdout
    assert not bgg_data.in_use(store)
    assert store.execute("SELECT count(*) FROM tags WHERE bgg_id IS NOT NULL").fetchone()[0] == 0
    assert not (covers / "bgg").exists()
    assert store.execute("SELECT count(*) FROM games").fetchone()[0] == 2  # our games stay
    for backup in (tmp_path / "backups").glob("*.db"):
        copy = sqlite3.connect(backup)
        assert copy.execute("SELECT count(*) FROM bgg_games").fetchone()[0] == 0
        assert copy.execute("SELECT count(*) FROM games").fetchone()[0] == 2
        copy.close()
        assert b"Castle Builders" not in backup.read_bytes()  # not even in free space
    assert b"Castle Builders" not in app.state.database.read_bytes()


def test_the_delete_command_needs_its_word(tmp_path):
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "casa_ludica.bgg_data"],
        env={"CASA_LUDICA_DATA": str(tmp_path), "PATH": ""},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0 and "delete-all" in result.stderr


# --- Pages ------------------------------------------------------------------------------------


def use_fake_bgg(app, fake=None):
    fake = fake or FakeBgg()
    app.state.bgg = client(fake)
    return fake


def test_without_a_token_no_page_mentions_bgg(app, admin, store):
    for path in ("/games", "/games/1", "/admin/games/1"):
        page = admin.get(path).text
        assert "Powered by BGG" not in page and "Find on BoardGameGeek" not in page
    assert admin.get("/admin/games/1/bgg").status_code == 404


def test_admin_finds_and_links_a_game(app, admin, store):
    use_fake_bgg(app)
    form = admin.get("/admin/games/1")
    assert "Find on BoardGameGeek" in form.text
    page = admin.get("/admin/games/1/bgg", params={"q": "Castle"})
    assert "Castle Builders" in page.text and "(2001)" in page.text
    linked = admin.post(
        "/admin/games/1/bgg", data={"bgg_id": CASTLE_BGG_ID}, follow_redirects=False
    )
    assert linked.status_code == 303 and linked.headers["location"] == "/admin/games/1"
    form = admin.get("/admin/games/1").text
    assert "Linked to" in form and "Complexity on BGG: 2.5 of 5 (2.27, 45 votes)" in form
    assert "Powered by BGG" in form


def test_a_game_added_from_a_title_search_is_linked_to_bggs_game_without_a_step(app, admin, store):
    from bgdb_sample import CASTLE_ID, TOWER_ID
    from test_import import form_values, use_fake_bgdb

    use_fake_bgdb(app)
    fake = use_fake_bgg(app)
    app.state.run_later = lambda work: work()
    page = admin.get("/admin/games/find", params={"q": "castle"}).text
    # The find page doesn't mention BGG, nor wait for it
    assert "BGG" not in page.split("<footer")[0]
    assert f'href="/admin/games/new?bgdb_id={CASTLE_ID}"' in page
    assert not fake.requests

    # BGDB dates the tower 2001, BGG 2003: not the same game for sure, so no link
    tower = form_values(admin.get(f"/admin/games/new?bgdb_id={TOWER_ID}").text)
    saved = admin.post("/admin/games", data=tower, follow_redirects=False)
    tower_id = int(saved.headers["location"].split("/")[2])
    assert bgg_data.linked(store, tower_id) is None

    form = admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text
    assert "BoardGameGeek #" not in form and "linked" not in form  # nothing about the pair
    saved = admin.post("/admin/games", data=form_values(form), follow_redirects=False)
    assert re.fullmatch(r"/games/\d+", saved.headers["location"])
    game_id = int(saved.headers["location"].split("/")[2])
    assert bgg_data.linked(store, game_id).bgg_id == CASTLE_BGG_ID
    from casa_ludica import pairing

    assert CASTLE_ID not in pairing._chosen  # the choice is used up by saving
    # BGG was asked for exactly the chosen game's names, the original first, once each
    searches = [
        dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.full_url).query))
        for r in fake.requests
        if r.full_url.split("?")[0].endswith("/search")
    ]
    castle = [q["query"] for q in searches if q.get("exact") == "1" and "Castle" in q["query"]]
    assert "Castle Builders" in castle and len(castle) == len(set(castle))
    assert all(q.get("exact") == "1" for q in searches)

    # Saving the same form again (a second copy) links nothing, even with BGG's game free again
    admin.post(f"/admin/games/{game_id}/bgg/unlink")
    again = admin.post("/admin/games", data=form_values(form), follow_redirects=False)
    assert bgg_data.linked(store, int(again.headers["location"].split("/")[2])) is None


def test_the_same_search_runs_once_and_few_wait(monkeypatch):
    import threading

    from casa_ludica import pairing

    release = threading.Event()
    asked = []

    class SlowBgg:
        enabled = True

        def search(self, query):
            asked.append(query)
            release.wait(5)
            return []

    slow = SlowBgg()
    monkeypatch.setattr(pairing, "_pending", {})
    first = pairing.search_ahead(slow, "Castle  builders")
    assert pairing.search_ahead(slow, "castle builders") is first
    pairing.search_ahead(slow, "b")
    pairing.search_ahead(slow, "c")
    assert pairing.search_ahead(slow, "d") is None  # three wait already
    release.set()
    first.result(timeout=5)
    for search in list(pairing._pending.values()):
        search.result(timeout=5)
    assert sorted(asked) == ["Castle builders", "b", "c"]
    # Each search is forgotten once done (its callback runs just after the result is out)
    for _ in range(100):
        if not pairing._pending:
            break
        threading.Event().wait(0.01)
    assert pairing._pending == {}


@pytest.mark.parametrize(
    "typed", ['"Castle Builders"', "„Castle Builders“", "«Castle Builders»", "»Castle Builders«"]
)
def test_a_title_in_quotes_is_searched_exactly(typed):
    fake = FakeBgg()
    found = client(fake).search(typed)
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(fake.requests[0].full_url).query))
    assert query["query"] == "Castle Builders" and query["exact"] == "1"
    assert found


def test_empty_quotes_ask_nothing():
    fake = FakeBgg()
    assert client(fake).search('""') == []
    assert not fake.requests


def test_a_long_name_keeps_its_closing_quote():
    from casa_ludica import bgdb, pairing

    hit = bgdb.Hit("x", "x", "A" * 150, None, 2001, 2, 4, False)
    (query,) = pairing._searches_for(hit)
    assert query.startswith('"') and query.endswith('"') and len(query) <= 100


def test_a_game_without_a_year_asks_bgg_for_nothing(app, admin, store, monkeypatch):
    from bgdb_sample import CASTLE, CASTLE_ID
    from test_import import use_fake_bgdb

    use_fake_bgdb(app)
    fake = use_fake_bgg(app)
    undated = {**CASTLE, "yearPublished": None}
    monkeypatch.setattr(app.state.bgdb, "game", lambda bgdb_id, language: undated)
    form = admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text
    assert "data-bgg-cover" not in form and not fake.requests


def test_a_refused_form_still_shows_the_cover(app, admin, store):
    from bgdb_sample import CASTLE_ID
    from test_import import form_values, use_fake_bgdb

    use_fake_bgdb(app)
    use_fake_bgg(app)
    values = form_values(admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text)
    refused = admin.post("/admin/games", data={**values, "title": ""})
    assert refused.status_code == 422 and "data-bgg-cover" in refused.text


def test_exact_and_broad_searches_are_kept_apart():
    fake = FakeBgg()
    source = client(fake)
    source.search("Castle Builders")
    source.search('"castle builders"')
    source.search('"Castle Builders"')
    assert len(fake.requests) == 2


def test_the_search_page_pages_through_many_results(app, admin, store, monkeypatch):
    use_fake_bgg(app)
    many = [bgg.Hit(700000 + n, f"Wave {n}", 2000, False) for n in range(65)]
    monkeypatch.setattr(app.state.bgg, "search", lambda query: many)
    first = admin.get("/admin/games/1/bgg", params={"q": "wave"}).text
    assert "Wave 0<" in first and "Wave 29<" in first and "Wave 30<" not in first
    assert "page=2" in first and "page=0" not in first and "Previous results" not in first
    assert "you find exactly that title" in first
    last = admin.get("/admin/games/1/bgg", params={"q": "wave", "page": 3}).text
    assert "Wave 60<" in last and "Wave 64<" in last and "More results</a>" not in last
    assert "page=2" in last
    beyond = admin.get("/admin/games/1/bgg", params={"q": "wave", "page": 9}).text
    assert "Wave 64<" in beyond and "Previous results" in beyond  # the last page
    assert 'aria-label="Pages"' in first
    assert admin.get("/admin/games/1/bgg", params={"q": "wave", "page": 0}).status_code == 422


def test_the_form_shows_the_cover_the_game_will_get(app, admin, store):
    from bgdb_sample import CASTLE_ID, TOWER_ID
    from test_import import form_values, use_fake_bgdb

    use_fake_bgdb(app)
    fake = use_fake_bgg(app)
    app.state.run_later = lambda work: work()
    admin.get("/admin/games/find", params={"q": "castle"})
    form = admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text
    assert f'data-bgg-cover="/admin/games/new/cover?bgdb_id={CASTLE_ID}"' in form
    assert "/static/bgg-cover.js" in form
    cover = admin.get("/admin/games/new/cover", params={"bgdb_id": CASTLE_ID})
    assert cover.status_code == 200 and cover.headers["content-type"] == "image/jpeg"
    assert cover.content[:2] == b"\xff\xd8"
    assert cover.headers["x-content-type-options"] == "nosniff"
    asked = len(fake.requests)
    again = admin.get("/admin/games/new/cover", params={"bgdb_id": CASTLE_ID})
    assert again.content == cover.content
    # The pair and BGG's game are kept; only the picture is fetched again (it isn't kept here)
    fetched = [r.full_url for r in fake.requests[asked:]]
    assert len(fetched) == 1 and "cf.geekdo-images.com" in fetched[0]
    # Saving links that same pair
    saved = admin.post("/admin/games", data=form_values(form), follow_redirects=False)
    game_id = int(saved.headers["location"].split("/")[2])
    assert bgg_data.linked(store, game_id).bgg_id == CASTLE_BGG_ID

    # No clear pair, nothing chosen, or not the admin: no cover
    admin.get(f"/admin/games/new?bgdb_id={TOWER_ID}")
    assert admin.get("/admin/games/new/cover", params={"bgdb_id": TOWER_ID}).status_code == 204
    assert admin.get("/admin/games/new/cover", params={"bgdb_id": "nope"}).status_code == 204
    owned = admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text  # in the collection now
    assert "data-bgg-cover" not in owned and "bgg-cover.js" not in owned


def test_without_bgg_the_form_asks_for_no_cover(app, admin, store):
    from bgdb_sample import CASTLE_ID
    from test_import import use_fake_bgdb

    use_fake_bgdb(app)
    form = admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text
    assert "data-bgg-cover" not in form
    assert admin.get("/admin/games/new/cover", params={"bgdb_id": CASTLE_ID}).status_code == 204


def test_a_saved_game_is_paired_even_while_other_searches_wait(app, admin, store, monkeypatch):
    from concurrent.futures import Future

    from bgdb_sample import CASTLE_ID
    from test_import import form_values, use_fake_bgdb

    from casa_ludica import pairing

    use_fake_bgdb(app)
    use_fake_bgg(app)
    app.state.run_later = lambda work: work()
    form = form_values(admin.get(f"/admin/games/new?bgdb_id={CASTLE_ID}").text)
    # Three other searches wait for BGG, so no new one may start
    monkeypatch.setattr(pairing, "_pending", {str(n): Future() for n in range(3)})
    saved = admin.post("/admin/games", data=form, follow_redirects=False)
    game_id = int(saved.headers["location"].split("/")[2])
    assert bgg_data.linked(store, game_id).bgg_id == CASTLE_BGG_ID


def test_a_link_made_meanwhile_is_never_replaced_by_the_background_link(app, store):
    from casa_ludica import matches

    use_fake_bgg(app)
    app.state.run_later = lambda work: work()
    bgg_data.link(store, app.state.covers, app.state.bgg, 1, TOWER_BGG_ID)
    matches.link(app, store, 1, CASTLE_BGG_ID)
    assert bgg_data.linked(store, 1).bgg_id == TOWER_BGG_ID
    # Also when the link comes in while BGG is being asked: checked again when storing
    with pytest.raises(bgg.BggError) as refused:
        bgg_data.link(store, app.state.covers, app.state.bgg, 1, CASTLE_BGG_ID, only_unlinked=True)
    assert refused.value.kind == "changed"
    assert bgg_data.linked(store, 1).bgg_id == TOWER_BGG_ID


def test_a_bgdb_hit_pairs_only_with_the_one_bgg_game_that_fits(store):
    from casa_ludica import bgdb, pairing

    def bgdb_hit(name, original=None, year=2001, expansion=False):
        return bgdb.Hit("x", "x", name, original, year, 2, 4, expansion)

    castle = bgg.Hit(5, "Castle Builders", 2001, False, ("Burgbauer", "Castle Builders"))
    remake = bgg.Hit(6, "Castle Builders", 2019, False, ("Castle Builders",))
    undated = bgg.Hit(7, "Castle Builders", None, False, ("Castle Builders",))
    pair = pairing.partner
    assert pair(store, bgdb_hit("BURGBAUER!"), [castle, remake]) == castle
    assert pair(store, bgdb_hit("Neu", original="Castle Builders"), [castle, remake]) == castle
    assert pair(store, bgdb_hit("Castle Builders", year=None), [castle]) is None
    assert pair(store, bgdb_hit("Castle Builders", year=2019), [castle, undated]) is None
    assert pair(store, bgdb_hit("Castle Builders"), [castle, undated]) == castle
    assert pair(store, bgdb_hit("?!"), [bgg.Hit(8, "!!", 2001, False, ("!!",))]) is None
    # A search cut off at BGG's limit may have dropped the right game
    others = [bgg.Hit(100 + n, f"Other {n}", 2001, False) for n in range(bgg.MAX_HITS - 1)]
    assert pair(store, bgdb_hit("Burgbauer"), [castle, *others]) is None
    assert pair(store, bgdb_hit("Burgbauer", expansion=True), [castle]) is None
    assert pair(store, bgdb_hit("Something"), [castle]) is None


def test_the_game_page_shows_bggs_values_where_ours_are_missing(app, admin, store, device):
    use_fake_bgg(app)
    admin.post("/admin/games/1/bgg", data={"bgg_id": CASTLE_BGG_ID})
    guest = device()
    page = guest.get("/games/1").text
    assert f'src="/covers/bgg/{CASTLE_BGG_ID}.jpg"' in page
    assert "Ages 10 and up (according to BGG)" in page
    assert "Best with 3, 4 players, says the BGG community (120 votes)" in page
    assert "some text, easy to memorise" in page
    assert "Players take turns &amp; &#34;stack&#34; walls." in page  # escaped for the page
    assert f"https://boardgamegeek.com/boardgame/{CASTLE_BGG_ID}" in page
    # The list shows the cover too, and every page credits BGG
    games = guest.get("/games").text
    assert f"/covers/bgg/{CASTLE_BGG_ID}-small.jpg" in games and "Powered by BGG" in games


def test_own_values_win_over_bggs(app, admin, store, device):
    use_fake_bgg(app)
    with store:
        store.execute("UPDATE games SET min_age = 8, description_en = 'Ours.' WHERE id = 1")
    admin.post("/admin/games/1/bgg", data={"bgg_id": CASTLE_BGG_ID})
    page = device().get("/games/1").text
    assert "according to BGG" not in page and "Ours." in page and "stack" not in page


def test_a_bgg_game_can_be_linked_only_once(app, admin, store):
    use_fake_bgg(app)
    admin.post("/admin/games/1/bgg", data={"bgg_id": CASTLE_BGG_ID})
    page = admin.post("/admin/games/2/bgg", data={"bgg_id": CASTLE_BGG_ID})
    assert page.status_code == 409 and "already linked to another game" in page.text
    search = admin.get("/admin/games/2/bgg", params={"q": "castle"}).text
    assert "Already linked to another game" in search


def test_a_bgg_problem_is_explained(app, admin, store):
    use_fake_bgg(app, FakeBgg(status=429, retry_after=300))
    page = admin.post("/admin/games/1/bgg", data={"bgg_id": CASTLE_BGG_ID})
    assert page.status_code == 502 and "Try again in 5 minutes" in page.text


def test_refresh_and_unlink(app, admin, store):
    fake = use_fake_bgg(app)
    admin.post("/admin/games/1/bgg", data={"bgg_id": CASTLE_BGG_ID})
    asked = len(fake.requests)
    admin.post("/admin/games/1/bgg/refresh")
    assert len(fake.requests) > asked
    admin.post("/admin/games/1/bgg/unlink")
    assert not bgg_data.in_use(store)
    assert "/covers/bgg/" not in admin.get("/games").text  # the footer still credits BGG (in use)


def test_deleting_a_game_removes_its_bgg_cover(app, admin, store):
    use_fake_bgg(app)
    admin.post("/admin/games/2/bgg", data={"bgg_id": CASTLE_BGG_ID})
    admin.post("/admin/games/2/delete")
    assert list((app.state.covers / "bgg").iterdir()) == []


def test_bgg_pages_are_for_the_admin_only(app, device, store):
    use_fake_bgg(app)
    guest = device()
    assert guest.get("/admin/games/1/bgg", follow_redirects=False).status_code in (303, 401, 403)
    response = guest.post("/admin/games/1/bgg", data={"bgg_id": 1}, follow_redirects=False)
    assert response.status_code in (303, 401, 403)
    assert not bgg_data.in_use(store)


# --- Ranking ----------------------------------------------------------------------------------


def test_ranking_reads_bggs_polls_once_per_update(app, store, monkeypatch):
    bgg_data.link(store, app.state.covers, client(), 1, CASTLE_BGG_ID)
    bgg_data.link(store, app.state.covers, client(), 2, TOWER_BGG_ID)
    facts = bgg_data.ranking_facts(store)
    assert facts == {1: (frozenset({3, 4}), False), 2: (frozenset(), False)}
    reads = []
    monkeypatch.setattr(bgg_data, "linked", lambda *args: reads.append(args))
    assert bgg_data.ranking_facts(store) == facts
    assert reads == []


def test_few_votes_on_the_best_count_are_ignored_and_much_text_is_noted(app, store):
    answer = thing().replace('totalvotes="120"', 'totalvotes="9"')
    # Most votes for "Extensive use of text" instead of "Some necessary text"
    answer = re.sub(r'(value="Some necessary text" numvotes=)"20"', r'\1"0"', answer)
    answer = re.sub(r'(value="Extensive use of text" numvotes=)"0"', r'\1"40"', answer)
    with store:
        store.execute(
            "INSERT INTO bgg_games (game_id, bgg_id, answer) VALUES (1, ?, ?)",
            (CASTLE_BGG_ID, answer),
        )
    assert bgg_data.ranking_facts(store)[1] == (frozenset(), True)


def test_suggestions_show_bggs_notes(app, admin, store, device):
    use_fake_bgg(app)
    admin.post("/admin/games/1/bgg", data={"bgg_id": CASTLE_BGG_ID})
    guest = device()
    guest.post("/profiles", data={"name": "Anna"})
    three = guest.get("/suggest?players=3").text
    assert "Best with exactly this many players, says the BGG community" in three
    assert "Powered by BGG" in three
    assert "Best with exactly" not in guest.get("/suggest?players=2").text


def test_suggestions_note_text_heavy_games(app, admin, store, device):
    answer = re.sub(r'(value="Some necessary text" numvotes=)"20"', r'\1"0"', thing())
    answer = re.sub(r'(value="Unplayable in another language" numvotes=)"0"', r'\1"50"', answer)
    with store:
        store.execute(
            "INSERT INTO bgg_games (game_id, bgg_id, answer) VALUES (1, ?, ?)",
            (CASTLE_BGG_ID, answer),
        )
    guest = device()
    guest.post("/profiles", data={"name": "Anna"})
    page = guest.get("/suggest?players=2").text
    assert page.count("Lots of text in the game (according to BGG)") == 1


def test_the_ranking_notices_a_new_link(app, store):
    assert bgg_data.ranking_facts(store) == {}
    bgg_data.link(store, app.state.covers, client(), 1, CASTLE_BGG_ID)
    assert bgg_data.ranking_facts(store)[1][0] == frozenset({3, 4})
    bgg_data.link(store, app.state.covers, client(), 1, TOWER_BGG_ID)
    assert bgg_data.ranking_facts(store)[1][0] == frozenset()
    bgg_data.unlink(store, app.state.covers, 1)
    assert bgg_data.ranking_facts(store) == {}


def test_delete_all_also_removes_a_saved_bgg_key(app, store):
    from casa_ludica import api_tokens

    api_tokens.save(store, "bgg", "bgg-key-4567")
    api_tokens.save(store, "bgdb", "bgdb-key-4567")
    backups = app.state.database.parent / "backups"
    backups.mkdir(exist_ok=True)
    store.execute(f"VACUUM INTO '{backups / 'now.db'}'")
    with closing(sqlite3.connect(backups / "old.db")) as old:  # from before migration 16
        old.execute("CREATE TABLE bgg_games (game_id INTEGER)")
        old.execute("CREATE TABLE tags (bgg_id INTEGER)")
    bgg_data.delete_all(store, app.state.covers, backups)
    assert api_tokens.saved(store) == {"bgdb": "bgdb-key-4567"}
    with closing(sqlite3.connect(backups / "now.db")) as copy:
        assert copy.execute("SELECT service FROM api_tokens").fetchall() == [("bgdb",)]
