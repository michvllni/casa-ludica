import re

import pytest
from test_games import add
from test_suggest import CARD_GAME, DICE_ROLLING


@pytest.fixture
def shelf(admin):
    add(
        admin,
        title="Catan",
        min_players="3",
        max_players="4",
        tag=DICE_ROLLING,
        min_minutes="60",
        max_minutes="120",
        min_age="10",
        **{"trait-13": "2.5"},
    )
    add(
        admin,
        title="Catan 5–6",
        base_game_id="1",
        min_players="5",
        max_players="6",
        min_minutes="90",
        max_minutes="150",
        min_age="10",
    )
    add(
        admin,
        title="Ökolopoly",
        min_players="1",
        max_players="6",
        tag=CARD_GAME,
        min_minutes="30",
        max_minutes="45",
        min_age="8",
        **{"trait-13": "3"},
    )
    add(
        admin,
        title="Jenga",
        min_players="2",
        max_players="8",
        min_minutes="15",
        max_minutes="15",
        min_age="6",
        new_tags="Action / Dexterity",
    )
    return admin


def listed(page):
    games = page.split('<ul class="games">')[1].split("</ul>")[0] if 'class="games"' in page else ""
    return re.findall(r"<strong>(.*?)</strong>", games)


def test_without_filters_everything_is_listed(shelf, device):
    page = device().get("/games").text
    assert listed(page) == ["Catan", "Jenga", "Ökolopoly"]
    assert "of 3 games" not in page
    assert '<p class="hint" role="status">3 games</p>' in page  # always counted (D100)
    german = device().get("/games", headers={"accept-language": "de"}).text
    assert "3 Spiele<" in german or "3 games<" in german


@pytest.mark.parametrize(
    "query, titles",
    [
        ("q=cat", ["Catan"]),
        ("q=OKOLO", ["Ökolopoly"]),  # without accents and case
        ("q=dice+rolling", ["Catan"]),  # tags
        ("q=5–6", ["Catan"]),  # expansion titles find their base game
        ("q=card+jen", []),  # every word has to match
        ("q=Oekolo", ["Ökolopoly"]),  # ue/oe/ae spelling
        ("q=%C3%96kolo", ["Ökolopoly"]),
        ("q=|", ["Catan", "Jenga", "Ökolopoly"]),  # no letters: ignored
        ("players=6", ["Catan", "Jenga", "Ökolopoly"]),  # Catan with its expansion
        ("players=7", ["Jenga"]),
        ("minutes=30", ["Jenga", "Ökolopoly"]),
        ("age=7", ["Jenga"]),
        ("complexity=2.5", ["Catan", "Jenga"]),  # no complexity counts as simple
        ("f=dice", ["Catan"]),
        ("f=dice&f=cards", []),
        ("f=dexterity", ["Jenga"]),
        ("f=nonsense&players=x&minutes=-5&complexity=2.3", ["Catan", "Jenga", "Ökolopoly"]),
    ],
)
def test_search_and_filters(shelf, device, query, titles):
    page = device().get(f"/games?{query}").text
    assert listed(page) == titles
    if titles:
        assert f"{len(titles)} of 3 games" in page
    else:
        assert "No game matches" in page


def test_expansion_needed_for_the_player_count_is_named(shelf, device):
    page = device().get("/games?players=6").text
    assert "With the expansion “Catan 5–6”" in page
    assert "With the expansion" not in device().get("/games?players=4").text


def test_filters_stay_filled_and_open(shelf, device):
    page = device().get("/games?q=cat&players=4&f=dice").text
    assert 'name="q" type="search" value="cat"' in page
    assert "<details open>" in page
    assert 'value="dice" checked' in page
    assert "<details>" in device().get("/games?q=cat").text


def test_empty_catalog_has_no_search(device):
    page = device().get("/games").text
    assert 'role="search"' not in page
    assert "No games yet" in page or "no games" in page.lower()


def test_expansion_tags_count_for_the_feature_filter(shelf, device):
    shelf.post(
        "/admin/games/2",
        data={
            "title": "Catan 5–6",
            "base_game_id": "1",
            "min_players": "5",
            "max_players": "6",
            "min_minutes": "90",
            "max_minutes": "150",
            "min_age": "10",
            "tag": "2",  # Card Game
        },
    )
    assert listed(device().get("/games?f=cards").text) == ["Catan", "Ökolopoly"]
