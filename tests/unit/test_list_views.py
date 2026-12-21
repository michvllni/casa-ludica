import re

from test_games import add


def titles(page):
    return re.findall(r'<a class="choice" href="/games/\d+">.*?<strong>(.*?)</strong>', page, re.S)


def test_sorted_by_title_or_any_level(admin, device):
    add(admin, title="Azul", **{"trait-15": "1", "trait-13": "2"})
    add(admin, title="Codenames", **{"trait-15": "5", "trait-13": "1"})
    add(admin, title="Brass", **{"trait-15": "1", "trait-13": "4"})
    add(admin, title="Dixit", **{"unrated-15": "1", "trait-13": "1"})
    phone = device()
    assert titles(phone.get("/games").text) == ["Azul", "Brass", "Codenames", "Dixit"]
    # One field per level, most first unless asked otherwise (D108); equal values keep the
    # title order, unrated games come last
    most = phone.get("/games?sort=communication").text
    assert titles(most) == ["Codenames", "Azul", "Brass", "Dixit"]
    assert '<option value="communication" selected>Communication</option>' in most
    assert '<option value="desc" selected>Descending</option>' in most
    # Ascending: the lowest complexity first, Dixit (1) before Azul (2)
    assert titles(phone.get("/games?sort=complexity&order=asc").text) == [
        "Codenames",
        "Dixit",
        "Azul",
        "Brass",
    ]
    by_complexity = phone.get("/games?sort=complexity&order=asc&q=s").text
    assert titles(by_complexity) == ["Codenames", "Brass"]  # with a search as well
    assert by_complexity.count('level-bar sorted"') == 2
    assert titles(phone.get("/games?sort=title&order=desc").text) == [
        "Dixit",
        "Codenames",
        "Brass",
        "Azul",
    ]
    # Links from before D108 still work
    old = phone.get("/games?sort=complexity-least").text
    assert titles(old) == ["Codenames", "Dixit", "Azul", "Brass"]
    assert '<option value="complexity" selected>' in old and '<option value="asc" selected>' in old
    for nonsense in ("sort=nope", "sort=complexity-sideways", "order=sideways", "sort=title"):
        page = phone.get(f"/games?{nonsense}").text
        assert titles(page) == ["Azul", "Brass", "Codenames", "Dixit"]
        assert '<option value="title" selected>' in page
        assert '<option value="asc" selected>' in page


def test_tiles_are_remembered_on_the_device(admin, device):
    add(admin, title="Azul")
    phone, other = device(), device()
    page = phone.get("/games").text
    assert '<ul class="games">' in page
    assert '<a href="/games?view=list" aria-current="true">List</a>' in page
    page = phone.get("/games?q=azul&view=tiles").text
    assert '<ul class="games tiles">' in page
    # The switch keeps the search
    assert '<a href="/games?q=azul&amp;view=list">List</a>' in page
    assert '<ul class="games tiles">' in phone.get("/games").text
    assert '<ul class="games">' in other.get("/games").text
    assert '<ul class="games">' in phone.get("/games?view=list").text
    assert '<ul class="games">' in phone.get("/games").text
    assert '<ul class="games">' in phone.get("/games?view=nonsense").text


def my_matches(page):
    return re.findall(r'<small class="match[^"]*">Your match: (.*?)</small>', page)


def test_logged_in_players_see_their_match(admin, device):
    """How well each game suits the logged-in player, as on the suggestions page (D123)."""
    # The card game can be played alone: that mustn't put it first when sorting by match
    add(admin, title="Card game", tag="2", min_players="1")
    add(admin, title="Dice game", tag="1")
    add(admin, title="Card expansion", tag="2", base_game_id="2")
    # Nobody logged in, or nothing said yet: no match, which would be 50 % everywhere
    assert my_matches(device().get("/games").text) == []
    newcomer = device()
    newcomer.post("/profiles", data={"name": "Cleo"})
    page = newcomer.get("/games").text
    assert my_matches(page) == []
    assert '<option value="match"' not in page
    assert newcomer.get("/games?sort=match").text.count('<option value="title" selected>') == 1

    anna = device()
    anna.post("/profiles", data={"name": "Anna"})
    anna.post("/me", data={"trait-3": "1"})  # likes dice
    page = anna.get("/games").text
    assert titles(page) == ["Card game", "Dice game"]
    card, dice = my_matches(page)
    assert int(dice.rstrip("%")) > int(card.rstrip("%"))
    assert '<option value="match">Best match</option>' in page
    assert titles(anna.get("/games?sort=match").text) == ["Dice game", "Card game"]
    assert titles(anna.get("/games?sort=match&order=asc").text) == ["Card game", "Dice game"]
    # The game page, and its expansions there
    game = anna.get("/games/2").text
    assert f'<p class="match">Your match: {dice}</p>' in game
    assert my_matches(game) == [card]  # the expansion's own match

    # A refused feature shows instead of a number, like on the suggestions page
    bo = device()
    bo.post("/profiles", data={"name": "Bo"})
    bo.post("/me", data={"trait-3": "-1"})
    page = bo.get("/games").text
    assert '<small class="match off">Your match: No thanks</small>' in page
    assert '<p class="match off">Your match: No thanks</p>' in bo.get("/games/2").text
    assert titles(bo.get("/games?sort=match").text) == ["Card game", "Dice game"]
