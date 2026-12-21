"""The JSON API for scripts (D83)."""

import html
import re

import pytest
from bgdb_sample import CASTLE_ID, TOWER_ID
from test_import import use_fake_bgdb

from casa_ludica import db

GAME = {
    "title": "Dice Tower",
    "min_players": 2,
    "max_players": 4,
    "min_minutes": 20,
    "max_minutes": 30,
}


@pytest.fixture
def key(admin):
    page = admin.post("/admin/api-access").text
    return re.search(r'<code class="api-key"[^>]*>([^<]+)</code>', page).group(1)


@pytest.fixture
def api(device, key):
    client = device()
    client.headers["Authorization"] = f"Bearer {key}"
    return client


def test_the_api_needs_the_key(app, device, admin, key):
    stranger = device()
    assert stranger.get("/api/v1/games").status_code == 401
    stranger.headers["Authorization"] = "Bearer wrong"
    assert stranger.get("/api/v1/games").status_code == 401
    assert stranger.post("/api/v1/games", json=GAME).status_code == 401
    assert stranger.patch("/api/v1/tags/1", json={"name": "Mine"}).status_code == 401
    assert stranger.delete("/api/v1/tags/1").status_code == 401
    stranger.headers["Authorization"] = f"Bearer {key}"
    assert stranger.get("/api/v1/games").status_code == 200
    # A new key replaces the old one; turning access off ends it
    admin.post("/admin/api-access")
    assert stranger.get("/api/v1/games").status_code == 401
    admin.post("/admin/api-access/revoke")
    assert "Access turned off" in admin.get("/admin/tokens?saved=revoked").text
    with db.connect(app.state.database) as database:
        assert database.execute("SELECT count(*) FROM api_access").fetchone()[0] == 0


def test_the_key_is_shown_once_and_only_its_hash_is_kept(app, admin, key):
    page = admin.get("/admin/tokens").text
    assert key not in page and "On, key from" in page
    with db.connect(app.state.database) as database:
        stored = database.execute("SELECT key_hash FROM api_access").fetchone()[0]
    assert key not in stored


def test_guessing_keys_is_limited(device, key):
    guesser = device()
    guesser.headers["Authorization"] = "Bearer wrong"
    codes = [guesser.get("/api/v1/games").status_code for _ in range(21)]
    assert codes[:20] == [401] * 20 and codes[20] == 429


def test_create_read_and_change_a_game(api):
    levels = {row["slug"] for row in api.get("/api/v1/levels").json()}
    assert {"complexity", "luck", "planning", "communication", "creativity"} <= levels
    created = api.post(
        "/api/v1/games",
        json={**GAME, "levels": {"luck": 3.5, "planning": 2}, "tags": ["Dice Rolling", "New One"]},
    )
    assert created.status_code == 201
    game = created.json()
    assert game["levels"] == {"luck": 3.5, "planning": 2.0}
    assert game["tags"] == ["Dice Rolling", "New One"]
    assert game["min_age"] == 0 and not game["has_cover"]

    changed = api.patch(
        f"/api/v1/games/{game['id']}",
        json={"min_age": 8, "levels": {"luck": None, "complexity": 1.5}},
    ).json()
    assert changed["min_age"] == 8 and changed["title"] == "Dice Tower"
    assert changed["levels"] == {"complexity": 1.5, "planning": 2.0}
    assert changed["tags"] == ["Dice Rolling", "New One"]  # untouched without "tags"
    assert api.patch(f"/api/v1/games/{game['id']}", json={"tags": []}).json()["tags"] == []
    assert api.get("/api/v1/games").json() == [api.get(f"/api/v1/games/{game['id']}").json()]
    # The game page shows what the API saved
    assert "Dice Tower" in api.get(game["page"]).text


@pytest.mark.parametrize(
    "change, status",
    [
        ({"levels": {"luck": 2.3}}, 422),
        ({"levels": {"luck": 6}}, 422),
        ({"levels": {"nonsense": 1}}, 422),
        ({"min_players": 5}, 422),  # more than max_players
        ({"title": "  "}, 422),
        ({"title": "Bell\x07"}, 422),
        ({"surprise": 1}, 422),
        ({"base_game_id": 999}, 422),
        ({"tags": ["x" * 61]}, 422),
    ],
)
def test_bad_changes_are_refused_and_change_nothing(api, change, status):
    game = api.post("/api/v1/games", json=GAME).json()
    assert api.patch(f"/api/v1/games/{game['id']}", json=change).status_code == status
    assert api.get(f"/api/v1/games/{game['id']}").json() == game


def test_missing_fields_and_games(api):
    assert api.post("/api/v1/games", json={"title": "Only a title"}).status_code == 422
    assert api.get("/api/v1/games/999").status_code == 404
    assert api.patch("/api/v1/games/999", json={"min_age": 1}).status_code == 404


def test_expansions_name_their_base_game(api):
    base = api.post("/api/v1/games", json=GAME).json()
    expansion = api.post(
        "/api/v1/games", json={**GAME, "title": "More", "base_game_id": base["id"]}
    )
    assert expansion.json()["base_game_id"] == base["id"]
    # A game with expansions can't become an expansion itself
    other = api.post("/api/v1/games", json={**GAME, "title": "Other"}).json()
    answer = api.patch(f"/api/v1/games/{base['id']}", json={"base_game_id": other["id"]})
    assert answer.status_code == 422


def test_games_from_bgdb_with_our_own_changes(app, api):
    use_fake_bgdb(app)
    hits = api.get("/api/v1/bgdb/search", params={"q": "Castle"}).json()
    assert {hit["bgdb_id"] for hit in hits} >= {CASTLE_ID}
    assert all(hit["game_id"] is None for hit in hits)
    game = api.post(
        "/api/v1/games", json={"bgdb_id": CASTLE_ID, "min_age": 12, "levels": {"luck": 4}}
    ).json()
    assert game["title"] == "Castle Builders" and game["min_players"] == 2
    assert game["min_age"] == 12  # ours wins over BGDB's 10
    assert game["levels"] == {"complexity": 2.0, "luck": 4.0}
    assert "Dice Rolling" in game["tags"] and game["bgdb_id"] == CASTLE_ID
    hits = api.get("/api/v1/bgdb/search", params={"q": "Castle"}).json()
    assert {hit["bgdb_id"]: hit["game_id"] for hit in hits}[CASTLE_ID] == game["id"]
    assert api.post("/api/v1/games", json={"bgdb_id": CASTLE_ID}).status_code == 409
    # The expansion finds its base game in the collection
    tower = api.post("/api/v1/games", json={"bgdb_id": TOWER_ID}).json()
    assert tower["base_game_id"] == game["id"]
    assert api.post("/api/v1/games", json={"bgdb_id": "not an id"}).status_code == 422
    assert api.post("/api/v1/games", json={"bgdb_id": "unknown-game"}).status_code == 404


def test_a_working_key_still_works_after_wrong_ones(device, api):
    guesser = device()
    guesser.headers["Authorization"] = "Bearer wrong"
    for _ in range(21):
        guesser.get("/api/v1/games")
    assert api.get("/api/v1/games").status_code == 200


def test_large_or_unmeasured_bodies_are_refused_before_the_key_is_checked(device, api):
    stranger = device()
    big = b'{"title": "' + b"x" * (64 * 1024) + b'"}'
    answer = stranger.post(
        "/api/v1/games", content=big, headers={"Content-Type": "application/json"}
    )
    assert answer.status_code == 413
    answer = api.post(
        "/api/v1/games",
        content=iter([b"{}"]),  # sent in chunks, without a length
        headers={"Content-Type": "application/json"},
    )
    assert answer.status_code == 411


def test_tags_reuse_existing_ones_whatever_the_case(api):
    game = api.post("/api/v1/games", json={**GAME, "tags": ["dice rolling", "TAKE THAT"]}).json()
    assert game["tags"] == ["Dice Rolling", "Take That"]


def test_an_import_is_checked_again_under_the_lock(app, api, monkeypatch):
    """Two parallel imports: the second one finds the first under the lock."""
    from casa_ludica import importer

    use_fake_bgdb(app)
    first = api.post("/api/v1/games", json={"bgdb_id": CASTLE_ID}).json()
    # As if the first import had not been saved yet when the second one looked
    real = importer.collection_ids
    calls = []

    def late(database):
        calls.append(1)
        return {} if len(calls) == 1 else real(database)

    monkeypatch.setattr(importer, "collection_ids", late)
    assert api.post("/api/v1/games", json={"bgdb_id": CASTLE_ID}).status_code == 409
    assert len(calls) == 2
    assert [g["id"] for g in api.get("/api/v1/games").json()] == [first["id"]]


def test_descriptions_are_cleaned_like_in_the_form(api):
    game = api.post("/api/v1/games", json={**GAME, "description_en": "  One\r\nTwo  "}).json()
    assert game["description_en"] == "One\nTwo"


def test_a_level_of_zero_is_kept(api):
    game = api.post("/api/v1/games", json={**GAME, "levels": {"luck": 0}}).json()
    assert game["levels"] == {"luck": 0.0}
    assert "0 out of 5" in api.get(game["page"]).text


def test_features_and_tags_list_what_a_game_can_be_tagged_with(api):
    features = {row["slug"]: row for row in api.get("/api/v1/features").json()}
    assert features["conflict"]["main_tag"] == "Take That"
    assert "Player Elimination" not in features["conflict"]["tags"]  # its own feature (D126)
    assert features["elimination"]["main_tag"] == "Player Elimination"
    assert features["theme"]["main_tag"] == "Thematic"
    assert "board" not in features  # dropped: almost every game has a board (D105)
    assert "complexity" not in features  # levels are not features

    api.post("/api/v1/games", json={**GAME, "tags": ["Take That", "Brand New"]})
    tags = {row["name"]: row for row in api.get("/api/v1/tags").json()}
    take_that = tags["Take That"]
    assert take_that == {
        "id": take_that["id"],
        "name": "Take That",
        "kind": "mechanic",
        "games": 1,
        "features": ["conflict"],
    }
    assert tags["Thematic"]["games"] == 0
    assert tags["Brand New"]["games"] == 1


def test_rotating_the_key_says_so_and_offers_an_env_file(admin):
    before = admin.get("/admin/tokens").text
    assert "Create a key" in before and "data-confirm" not in before  # nothing to lose yet
    first = admin.post("/admin/api-access").text
    assert "Key rotated" not in first
    key = re.search(r'<code class="api-key" id="api-key">([^<]+)</code>', first).group(1)
    assert f"CASA_LUDICA_URL=http://testserver\nCASA_LUDICA_API_KEY={key}\n" in first

    page = admin.get("/admin/tokens").text
    assert "Rotate the key" in page and "stops working at once" in page
    assert key not in page  # shown only once
    assert "Key rotated: the old one no longer works." in admin.post("/admin/api-access").text


# --- BoardGameGeek ----------------------------------------------------------------------------


@pytest.fixture
def with_bgg(app):
    from test_bgg import FakeBgg
    from test_bgg import client as bgg_client

    fake = FakeBgg()
    app.state.bgg = bgg_client(fake)
    return fake


def test_bgg_search_comes_30_a_page(app, api, with_bgg, monkeypatch):
    from casa_ludica import bgg

    many = [bgg.Hit(700000 + n, f"Wave {n}", 2000, False) for n in range(65)]
    monkeypatch.setattr(app.state.bgg, "search", lambda query: many)
    first = api.get("/api/v1/bgg/search", params={"q": "wave"}).json()
    third = api.get("/api/v1/bgg/search", params={"q": "wave", "page": 3}).json()
    assert len(first) == 30 and first[0]["name"] == "Wave 0"
    assert [hit["name"] for hit in third] == [f"Wave {n}" for n in range(60, 65)]


def test_bgg_search_and_link(app, api, with_bgg):
    from bgg_sample import CASTLE_BGG_ID

    game_id = api.post("/api/v1/games", json=GAME).json()["id"]
    assert api.get(f"/api/v1/games/{game_id}").json()["bgg"] is None
    hits = api.get("/api/v1/bgg/search", params={"q": "Castle"}).json()
    castle = next(hit for hit in hits if hit["bgg_id"] == CASTLE_BGG_ID)
    assert castle["game_id"] is None and set(castle) == {
        "bgg_id",
        "name",
        "year",
        "expansion",
        "game_id",
    }

    linked = api.post(f"/api/v1/games/{game_id}/bgg", json={"bgg_id": CASTLE_BGG_ID})
    assert linked.status_code == 200
    assert linked.json()["bgg"]["id"] == CASTLE_BGG_ID
    assert (app.state.covers / f"bgg/{CASTLE_BGG_ID}.jpg").is_file()
    hits = api.get("/api/v1/bgg/search", params={"q": "Castle"}).json()
    assert next(h for h in hits if h["bgg_id"] == CASTLE_BGG_ID)["game_id"] == game_id

    # Another game can't take the same BGG game; unlinking frees it
    other = api.post("/api/v1/games", json=GAME | {"title": "Other"}).json()["id"]
    asked = len(with_bgg.requests)
    with_bgg.status = 500  # refused before BGG is asked, whatever BGG would say
    taken = api.post(f"/api/v1/games/{other}/bgg", json={"bgg_id": CASTLE_BGG_ID})
    assert taken.status_code == 409 and len(with_bgg.requests) == asked
    with_bgg.status = None
    unlinked = api.delete(f"/api/v1/games/{game_id}/bgg")
    assert unlinked.status_code == 200 and unlinked.json()["bgg"] is None
    assert not (app.state.covers / f"bgg/{CASTLE_BGG_ID}.jpg").exists()


def test_bgg_without_a_key_or_with_bad_requests(app, api, with_bgg):
    game_id = api.post("/api/v1/games", json=GAME).json()["id"]
    assert api.post("/api/v1/games/999/bgg", json={"bgg_id": 5}).status_code == 404
    assert api.post(f"/api/v1/games/{game_id}/bgg", json={"bgg_id": 0}).status_code == 422
    assert api.post(f"/api/v1/games/{game_id}/bgg", json={"bgg_id": 5, "x": 1}).status_code == 422
    with_bgg.status = 429
    limited = api.get("/api/v1/bgg/search", params={"q": "Castle"})
    assert limited.status_code == 429
    app.state.bgg.use_token(app.state.bgg.token)  # a new key ends BGG's wait
    with_bgg.status = 202
    busy = api.get("/api/v1/bgg/search", params={"q": "Busy"})
    assert busy.status_code == 503 and busy.headers["retry-after"] == "10"
    assert "try again" in busy.json()["detail"]
    asked = len(with_bgg.requests)
    app.state.bgg.use_token(None)
    no_key = api.get("/api/v1/bgg/search", params={"q": "Castle"})
    assert no_key.status_code == 503 and "no key" in no_key.json()["detail"]
    assert api.post(f"/api/v1/games/{game_id}/bgg", json={"bgg_id": 5}).status_code == 503
    assert len(with_bgg.requests) == asked  # BGG isn't asked without a key


def test_bgg_needs_the_key(device):
    assert device().get("/api/v1/bgg/search", params={"q": "x"}).status_code == 401
    assert device().post("/api/v1/games/1/bgg", json={"bgg_id": 5}).status_code == 401
    assert device().delete("/api/v1/games/1/bgg").status_code == 401


def test_a_delete_needs_no_length_but_chunks_are_still_refused(device, api):
    assert api.delete("/api/v1/games/999/bgg").status_code == 404
    chunked = api.request(
        "DELETE", "/api/v1/games/999/bgg", headers={"Transfer-Encoding": "chunked"}
    )
    assert chunked.status_code == 411


def test_a_games_levels_show_in_the_levels_own_order(api):
    """Not by value: every game lists them the same way (D94)."""
    levels = {"luck": 1, "planning": 2, "complexity": 5, "communication": 4}
    game_id = api.post("/api/v1/games", json=GAME | {"levels": levels}).json()["id"]
    order = [level["slug"] for level in api.get("/api/v1/levels").json()]
    names = {level["slug"]: level["name_en"] for level in api.get("/api/v1/levels").json()}
    page = api.get(f"/games/{game_id}").text.split('<dl class="strengths">')[1]
    shown = sorted(levels, key=lambda slug: page.index(f"<dt>{html.escape(names[slug])}</dt>"))
    assert shown == [slug for slug in order if slug in levels]


def test_the_game_list_shows_each_games_levels_as_bars(api):
    """Six bars in the levels' own order; an unrated level is an empty track (D95)."""
    rated = api.post("/api/v1/games", json=GAME | {"levels": {"luck": 2.5, "complexity": 5}})
    api.post("/api/v1/games", json=GAME | {"title": "Unrated"})
    page = api.get("/games").text
    order = [level["name_en"] for level in api.get("/api/v1/levels").json()]
    assert "Bars, left to right:" in page
    item = page.split(f'href="/games/{rated.json()["id"]}"')[1].split("</li>")[0]
    label = re.search(r'class="level-bars" role="img" aria-label="([^"]+)"', item).group(1)
    label = html.unescape(label)
    assert [part.split(":")[0] for part in label.split(", ")] == order
    assert "Luck: 2.5 out of 5" in label and "Complexity: 5 out of 5" in label
    assert "Planning & strategy: Not rated" in label
    heights = re.findall(r'style="height: ([\d.]+)%"', item)
    assert [float(h) for h in heights] == [50, 0, 100, 0, 0, 0]
    assert item.count('class="level-bar unrated"') == len(order) - 2


def tag_ids(api):
    return {row["name"]: row for row in api.get("/api/v1/tags").json()}


def test_tags_are_renamed_merged_and_deleted(api):
    """D111: the same clean-up as in Admin -> Tags."""
    game = api.post("/api/v1/games", json={**GAME, "tags": ["dice game", "Dice Rolling"]}).json()
    other = api.post(
        "/api/v1/games", json={**GAME, "title": "Other", "tags": ["dice game", "Old Name"]}
    ).json()
    tags = tag_ids(api)
    # Renamed: same id, new name
    renamed = api.patch(f"/api/v1/tags/{tags['Old Name']['id']}", json={"name": "  New   Name "})
    assert renamed.json() == {**tags["Old Name"], "name": "New Name", "merged": False}
    # Merged into an existing tag: its games and its features stay with that one
    merged = api.patch(f"/api/v1/tags/{tags['dice game']['id']}", json={"name": "Dice Rolling"})
    assert merged.json()["id"] == tags["Dice Rolling"]["id"]
    assert merged.json()["merged"] is True
    assert merged.json()["games"] == 2
    assert merged.json()["features"] == ["dice"]
    assert api.get(f"/api/v1/games/{other['id']}").json()["tags"] == ["Dice Rolling", "New Name"]
    assert api.get(f"/api/v1/games/{game['id']}").json()["tags"] == ["Dice Rolling"]
    assert "dice game" not in tag_ids(api)
    # Deleted: taken off its games
    deleted = api.delete(f"/api/v1/tags/{tags['Old Name']['id']}")
    assert deleted.json() == {"deleted": "New Name", "games": 1}
    assert api.get(f"/api/v1/games/{other['id']}").json()["tags"] == ["Dice Rolling"]


def test_tag_changes_that_are_refused(api):
    tags = tag_ids(api)
    dice = tags["Dice Rolling"]["id"]
    for name in ("", "   ", "two\nnames", "x" * 61, "bell\a"):
        assert api.patch(f"/api/v1/tags/{dice}", json={"name": name}).status_code == 422
    assert api.patch(f"/api/v1/tags/{dice}", json={"name": "A", "kind": "x"}).status_code == 422
    assert api.patch("/api/v1/tags/99999", json={"name": "Nope"}).status_code == 404
    assert api.delete("/api/v1/tags/99999").status_code == 404
    # A tag a feature counts stays: features are set up in the admin area
    refused = api.delete(f"/api/v1/tags/{dice}")
    assert refused.status_code == 409
    assert "dice" in refused.json()["detail"]
    assert "Dice Rolling" in tag_ids(api)


# --- Features, lending, plays, covers (D111, D112) ---------------------------------------------


def test_a_feature_gets_its_tags_and_main_tag(api):
    api.post("/api/v1/games", json={**GAME, "tags": ["Dice Rolling"]})
    dice = api.put(
        "/api/v1/features/dice/tags",
        json={"tags": ["dice rolling", "Brand New Dice"], "main_tag": "Brand New Dice"},
    ).json()
    assert dice["slug"] == "dice"
    assert sorted(dice["tags"]) == ["Brand New Dice", "Dice Rolling"]  # BGG's spelling kept
    assert dice["main_tag"] == "Brand New Dice"
    assert tag_ids(api)["Brand New Dice"]["features"] == ["dice"]
    # Without a main tag; a tag left out no longer counts
    dice = api.put("/api/v1/features/dice/tags", json={"tags": ["Dice Rolling"]}).json()
    assert dice["tags"] == ["Dice Rolling"] and dice["main_tag"] is None
    assert "Brand New Dice" not in tag_ids(api)  # no game, no feature: gone (D113)
    refused = (
        ("dice", {"tags": ["A"], "main_tag": "B"}),
        ("dice", {"tags": ["bell\a"]}),
        ("dice", {"tags": ["A"], "extra": 1}),
        ("dice", {"tags": ["x"] * 41}),
    )
    for slug, body in refused:
        assert api.put(f"/api/v1/features/{slug}/tags", json=body).status_code == 422
    # Up to 40 tags; a line break is a space, not a second tag; the main tag is found the way
    # the database finds names (A to Z in any case), so "ärger" isn't "Ärger"
    many = [f"Tag {n}" for n in range(40)]
    assert len(api.put("/api/v1/features/dice/tags", json={"tags": many}).json()["tags"]) == 40
    one = api.put("/api/v1/features/dice/tags", json={"tags": ["Roll\nand  Write"]}).json()
    assert one["tags"] == ["Roll and Write"]
    umlaut = {"tags": ["Ärger"], "main_tag": "ärger"}
    assert api.put("/api/v1/features/dice/tags", json=umlaut).status_code == 422
    umlaut["main_tag"] = "Ärger"
    assert api.put("/api/v1/features/dice/tags", json=umlaut).json()["main_tag"] == "Ärger"
    assert api.put("/api/v1/features/complexity/tags", json={"tags": []}).status_code == 404
    assert api.put("/api/v1/features/nope/tags", json={"tags": []}).status_code == 404


def test_lending_through_the_api(device, api):
    from test_lobbies import person

    person(device, "Bo")
    game = api.post("/api/v1/games", json=GAME).json()
    assert game["lent_to"] is None and api.get("/api/v1/loans").json() == []
    lent = api.post(f"/api/v1/games/{game['id']}/loan", json={"name": " bo "})
    assert lent.status_code == 201
    assert lent.json()["lent_to"]["name"] == "Bo"
    assert [loan["name"] for loan in api.get("/api/v1/loans").json()] == ["Bo"]
    again = api.post(f"/api/v1/games/{game['id']}/loan", json={"name": "Bo"})
    assert again.status_code == 409
    nobody = api.post(f"/api/v1/games/{game['id']}/loan", json={"name": "Nobody"})
    assert nobody.status_code == 422
    assert api.post("/api/v1/games/99999/loan", json={"name": "Bo"}).status_code == 404
    back = api.delete(f"/api/v1/games/{game['id']}/loan")
    assert back.json()["lent_to"] is None and api.get("/api/v1/loans").json() == []
    assert api.delete(f"/api/v1/games/{game['id']}/loan").status_code == 200  # nothing to do


def test_plays_through_the_api(device, api):
    from test_lobbies import person

    person(device, "Anna")
    person(device, "Bo")
    game = api.post("/api/v1/games", json=GAME).json()
    other = api.post("/api/v1/games", json={**GAME, "title": "Other"}).json()
    first = api.post(
        "/api/v1/plays",
        json={"game_id": game["id"], "players": ["bo", "Anna", "Bo"], "played_on": "2026-11-01"},
    )
    assert first.status_code == 201
    assert first.json() | {"id": 0} == {
        "id": 0,
        "game_id": game["id"],
        "title": "Dice Tower",
        "played_on": "2026-11-01",
        "players": ["Anna", "Bo"],
        "stars": None,
    }
    api.post("/api/v1/plays", json={"game_id": other["id"], "players": ["Anna"]})
    plays = api.get("/api/v1/plays").json()
    assert [play["title"] for play in plays] == ["Other", "Dice Tower"]  # newest first
    assert [p["title"] for p in api.get(f"/api/v1/plays?game_id={game['id']}").json()] == [
        "Dice Tower"
    ]
    assert len(api.get("/api/v1/plays?limit=1").json()) == 1
    read = api.get(f"/api/v1/games/{game['id']}").json()
    assert read["plays"] == 1 and read["last_played"] == "2026-11-01"
    for body, status in (
        ({"game_id": game["id"], "players": ["Nobody"]}, 422),
        ({"game_id": game["id"], "players": []}, 422),
        ({"game_id": game["id"], "players": ["Anna"], "played_on": "2999-01-01"}, 422),
        ({"game_id": game["id"], "players": ["Anna"], "played_on": "yesterday"}, 422),
        ({"game_id": 99999, "players": ["Anna"]}, 404),
    ):
        assert api.post("/api/v1/plays", json=body).status_code == status


def photo(colour="teal", kind="JPEG"):
    from io import BytesIO

    from PIL import Image

    data = BytesIO()
    Image.new("RGB", (800, 600), colour).save(data, kind)
    return data.getvalue()


def test_covers_are_read_and_replaced(app, api, with_bgg):
    from bgg_sample import CASTLE_BGG_ID

    game = api.post("/api/v1/games", json=GAME).json()
    assert api.get(f"/api/v1/games/{game['id']}/cover").status_code == 404
    # BGG's cover, from what was stored when linking: BGG isn't asked again
    api.post(f"/api/v1/games/{game['id']}/bgg", json={"bgg_id": CASTLE_BGG_ID})
    asked = len(with_bgg.requests)
    bgg_cover = api.get(f"/api/v1/games/{game['id']}/cover")
    assert bgg_cover.headers["content-type"] == "image/jpeg"
    assert bgg_cover.content == (app.state.covers / f"bgg/{CASTLE_BGG_ID}.jpg").read_bytes()
    assert len(with_bgg.requests) == asked
    assert api.get(f"/api/v1/games/{game['id']}").json()["has_bgg_cover"] is True

    # An own photo comes first; BGG's stays available
    put = api.put(
        f"/api/v1/games/{game['id']}/cover",
        content=photo("teal", "PNG"),
        headers={"content-type": "image/png"},
    )
    assert put.status_code == 200 and put.json()["has_cover"] is True
    own = api.get(f"/api/v1/games/{game['id']}/cover").content
    assert own == api.get(f"/api/v1/games/{game['id']}/cover?source=own").content
    assert own != bgg_cover.content
    assert api.get(f"/api/v1/games/{game['id']}/cover?source=bgg").content == bgg_cover.content
    first_file = {path.name for path in app.state.covers.glob("*.jpg")}
    api.put(
        f"/api/v1/games/{game['id']}/cover",
        content=photo("navy"),
        headers={"content-type": "image/jpeg"},
    )
    assert len(list(app.state.covers.glob("*.jpg"))) == 1  # the old photo is gone
    assert {path.name for path in app.state.covers.glob("*.jpg")} != first_file
    # Removing the own photo shows BGG's again
    removed = api.delete(f"/api/v1/games/{game['id']}/cover").json()
    assert removed["has_cover"] is False and not list(app.state.covers.glob("*.jpg"))
    assert api.get(f"/api/v1/games/{game['id']}/cover").content == bgg_cover.content
    assert api.get(f"/api/v1/games/{game['id']}/cover?source=own").status_code == 404


def test_bad_covers_are_refused(app, api):
    game = api.post("/api/v1/games", json=GAME).json()
    url = f"/api/v1/games/{game['id']}/cover"
    assert api.put(url, content=photo(), headers={"content-type": "text/plain"}).status_code == 415
    assert (
        api.put(url, content=b"not a picture", headers={"content-type": "image/jpeg"}).status_code
        == 422
    )
    assert (
        api.put(
            "/api/v1/games/99999/cover", content=photo(), headers={"content-type": "image/jpeg"}
        ).status_code
        == 404
    )
    assert api.get(f"{url}?source=elsewhere").status_code == 422
    assert not list(app.state.covers.glob("*.jpg"))  # nothing left behind
    # Photos may be large, other API bodies not
    big = {"content-type": "image/jpeg", "content-length": str(30 * 1024 * 1024)}
    assert api.put(url, content=b"", headers=big).status_code == 413


def test_covers_need_the_key(device, api):
    game = api.post("/api/v1/games", json=GAME).json()
    stranger = device()
    assert stranger.get(f"/api/v1/games/{game['id']}/cover").status_code == 401
    put = stranger.put(
        f"/api/v1/games/{game['id']}/cover", content=photo(), headers={"content-type": "image/jpeg"}
    )
    assert put.status_code == 401
    assert stranger.get("/api/v1/loans").status_code == 401
    assert stranger.get("/api/v1/plays").status_code == 401


def test_unused_tags_disappear_by_themselves(app, api):
    """D113: a tag no game has and no feature counts is removed; a feature's tag stays."""
    game = api.post("/api/v1/games", json={**GAME, "tags": ["Short Lived", "Dice Rolling"]}).json()
    other = api.post("/api/v1/games", json={**GAME, "title": "Other", "tags": ["Shared"]}).json()
    api.patch(f"/api/v1/games/{game['id']}", json={"tags": ["Dice Rolling", "Shared"]})
    tags = tag_ids(api)
    assert "Short Lived" not in tags
    assert tags["Shared"]["games"] == 2
    assert tags["Thematic"]["games"] == 0  # a feature counts it
    api.patch(f"/api/v1/games/{other['id']}", json={"tags": []})
    api.patch(f"/api/v1/games/{game['id']}", json={"tags": []})
    tags = tag_ids(api)
    assert "Shared" not in tags and "Dice Rolling" in tags  # dice counts it
    assert all(tag["games"] or tag["features"] for tag in tags.values())


def test_deleting_a_game_or_feature_takes_its_lone_tags(app, admin, api):
    from contextlib import closing

    game = api.post("/api/v1/games", json={**GAME, "tags": ["Only Here"]}).json()
    admin.post(f"/admin/games/{game['id']}/delete")
    assert "Only Here" not in tag_ids(api)
    api.put("/api/v1/features/dice/tags", json={"tags": ["Dice Rolling", "Feature Only"]})
    assert "Feature Only" in tag_ids(api)
    with closing(db.connect(app.state.database)) as database:
        dice = database.execute("SELECT id FROM traits WHERE slug = 'dice'").fetchone()[0]
    admin.post(f"/admin/traits/{dice}/delete")
    assert "Feature Only" not in tag_ids(api)


def test_the_migration_clears_tags_left_behind(tmp_path):
    from contextlib import closing
    from pathlib import Path

    from casa_ludica.app import create_app

    create_app(tmp_path)
    path = tmp_path / "casa-ludica.db"
    with closing(db.connect(path)) as database, database:
        database.execute("INSERT INTO tags (name, kind) VALUES ('Left Behind', 'category')")
    # Runs the migration's SQL again on the data, as from version 25
    migration = Path(db.__file__).parent / "migrations" / "0026_unused_tags.sql"
    with closing(db.connect(path)) as database:
        database.executescript(migration.read_text())
        names = {row[0] for row in database.execute("SELECT name FROM tags")}
    assert "Left Behind" not in names and "Thematic" in names


def test_a_tag_removed_meanwhile_is_made_again(app, api, monkeypatch):
    """D113 review: names are looked up before the lock; a parallel save may remove the tag."""
    from casa_ludica import games

    holder = api.post("/api/v1/games", json={**GAME, "tags": ["Foo"]}).json()
    game = api.post("/api/v1/games", json={**GAME, "title": "Other"}).json()
    real = games.save_game

    def parallel_save_first(database, *args, **kwargs):
        # The other game drops Foo just before this save gets the lock
        database.execute("DELETE FROM game_tags WHERE game_id = ?", (holder["id"],))
        games.drop_unused_tags(database)
        return real(database, *args, **kwargs)

    monkeypatch.setattr(games, "save_game", parallel_save_first)
    saved = api.patch(f"/api/v1/games/{game['id']}", json={"tags": ["Foo"]}).json()
    assert saved["tags"] == ["Foo"]


# Places where games are kept (D114)


def test_places_through_the_api(api):
    assert api.get("/api/v1/locations").json() == []
    shelf = api.post("/api/v1/locations", json={"name": " Shelf "})
    assert shelf.status_code == 201 and shelf.json() == {"id": 1, "name": "Shelf", "games": 0}
    assert api.post("/api/v1/locations", json={"name": "SHELF"}).status_code == 409
    for nonsense in ("", "   ", "x" * 41, "line\nbreak\a"):
        assert api.post("/api/v1/locations", json={"name": nonsense}).status_code == 422
    assert api.post("/api/v1/locations", json={"name": "Keller"}).json()["id"] == 2

    game = api.post("/api/v1/games", json={**GAME, "location": "shelf"}).json()
    assert game["location"] == "Shelf"
    assert api.get("/api/v1/locations").json()[1] == {"id": 1, "name": "Shelf", "games": 1}
    moved = api.patch(f"/api/v1/games/{game['id']}", json={"location": "Keller"})
    assert moved.json()["location"] == "Keller"
    # Other changes keep the place; an unknown place is refused and changes nothing
    assert (
        api.patch(f"/api/v1/games/{game['id']}", json={"title": "X"}).json()["location"] == "Keller"
    )
    unknown = api.patch(f"/api/v1/games/{game['id']}", json={"location": "Attic", "title": "Y"})
    assert unknown.status_code == 422
    assert api.get(f"/api/v1/games/{game['id']}").json()["title"] == "X"

    renamed = api.patch("/api/v1/locations/2", json={"name": "Keller, Kiste 2"})
    assert renamed.json() == {"id": 2, "name": "Keller, Kiste 2", "games": 1}
    assert api.patch("/api/v1/locations/2", json={"name": "shelf"}).status_code == 409
    assert api.patch("/api/v1/locations/9", json={"name": "Attic"}).status_code == 404
    assert api.get(f"/api/v1/games/{game['id']}").json()["location"] == "Keller, Kiste 2"

    deleted = api.delete("/api/v1/locations/2")
    assert deleted.json() == {"deleted": "Keller, Kiste 2", "games": 1}
    assert api.delete("/api/v1/locations/2").status_code == 404
    assert api.get(f"/api/v1/games/{game['id']}").json()["location"] is None
    assert [row["name"] for row in api.get("/api/v1/locations").json()] == ["Shelf"]
    api.patch(f"/api/v1/games/{game['id']}", json={"location": "Shelf"})
    cleared = api.patch(f"/api/v1/games/{game['id']}", json={"location": None})
    assert cleared.json()["location"] is None
    api.patch(f"/api/v1/games/{game['id']}", json={"location": "Shelf"})
    blank = api.patch(f"/api/v1/games/{game['id']}", json={"location": "  "})
    assert blank.json()["location"] is None


def test_places_need_the_key(device, key):
    stranger = device()
    assert stranger.get("/api/v1/locations").status_code == 401
    assert stranger.post("/api/v1/locations", json={"name": "Shelf"}).status_code == 401


# Hidden characters (D116)
HIDDEN_RUN = "\ufe0d\ufe02\ufe0d\ufe04\ufe0f\ufe08\ufe0e\ufe09"


def test_saving_a_game_drops_them(api):
    game = api.post(
        "/api/v1/games",
        json={
            "title": f"Dice{HIDDEN_RUN} Tower",
            "min_players": 2,
            "max_players": 4,
            "min_minutes": 20,
            "max_minutes": 30,
            "description_de": f"Würfel{HIDDEN_RUN} fallen.",
        },
    ).json()
    assert (game["title"], game["description_de"]) == ("Dice Tower", "Würfel fallen.")
    changed = api.patch(
        f"/api/v1/games/{game['id']}", json={"description_en": f"Dice{HIDDEN_RUN}."}
    )
    assert changed.json()["description_en"] == "Dice."
