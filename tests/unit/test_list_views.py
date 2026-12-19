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
    # Most or least first; equal values keep the title order, unrated games come last
    most = phone.get("/games?sort=communication-most").text
    assert titles(most) == ["Codenames", "Azul", "Brass", "Dixit"]
    assert '<option value="communication-most" selected>Communication: most first</option>' in most
    # Least first: the lowest complexity first, Dixit (1) before Azul (2)
    assert titles(phone.get("/games?sort=complexity-least").text) == [
        "Codenames",
        "Dixit",
        "Azul",
        "Brass",
    ]
    by_complexity = phone.get("/games?sort=complexity-least&q=s").text
    assert titles(by_complexity) == ["Codenames", "Brass"]  # with a search as well
    assert by_complexity.count('level-bar sorted"') == 2
    for nonsense in ("nope-most", "complexity-sideways", "-most", "title"):
        page = phone.get(f"/games?sort={nonsense}").text
        assert titles(page) == ["Azul", "Brass", "Codenames", "Dixit"]
        assert '<option value="title" selected>' in page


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
