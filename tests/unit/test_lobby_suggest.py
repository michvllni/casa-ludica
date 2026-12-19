import re

from test_games import add
from test_lobbies import open_lobby, person
from test_voting import game_ids, lobby_row, vote


def setup(admin, device, games=6, count=2, people=("Anna", "Bo")):
    for n in range(games):
        add(admin, title=f"Game {n}", min_players="1", max_players="6")
    add(admin, title="Huge", min_players="5", max_players="8")
    phones = [person(device, name) for name in people]
    code = open_lobby(phones[0], count=str(count))
    for phone in phones[1:]:
        phone.post(f"/lobbies/{code}/join")
    return code, phones


def game_id(page, title):
    return int(re.search(rf'<a href="/games/(\d+)"><strong>{re.escape(title)}</strong>', page)[1])


def suggest(phone, code, game, back=""):
    return phone.post(f"/lobbies/{code}/suggest", data={"game": str(game), "back": back})


def test_list_shows_every_game_with_its_state(admin, device):
    code, (anna, _) = setup(admin, device)
    page = anna.get(f"/lobbies/{code}/games").text
    titles = re.findall(r'<a href="/games/\d+"><strong>(.*?)</strong>', page)
    assert len(titles) == 7
    assert titles[-1] == "Huge"  # doesn't fit 2 players, so last
    assert "Doesn&#39;t fit the number of players" in page
    assert page.count("Already among the suggestions") == 2
    assert page.count("Suggest Game") == 4
    by_title = anna.get(f"/lobbies/{code}/games?sort=title&q=game").text
    assert re.findall(r"<strong>(Game \d)</strong>", by_title) == [f"Game {n}" for n in range(6)]
    # Any level and either order here too (D108)
    backwards = anna.get(f"/lobbies/{code}/games?sort=title&order=desc&q=game").text
    assert re.findall(r"<strong>(Game \d)</strong>", backwards) == [
        f"Game {n}" for n in range(5, -1, -1)
    ]
    worst = anna.get(f"/lobbies/{code}/games?order=asc").text
    assert re.findall(r'<a href="/games/\d+"><strong>(.*?)</strong>', worst)[0] == "Huge"
    assert '<option value="complexity">Complexity</option>' in worst


def test_suggestions_come_in_addition(admin, app, device):
    code, (anna, bo) = setup(admin, device)
    page = anna.get(f"/lobbies/{code}/games").text
    extra = game_id(page, "Game 5")
    response = suggest(bo, code, extra, back="q=game&sort=title")
    assert response.url.path == f"/lobbies/{code}/games"
    assert response.url.query == b"q=game&sort=title&done=suggested"
    assert "Suggested by you" in response.text
    suggest(anna, code, extra)
    lobby = anna.get(f"/lobbies/{code}").text
    assert "Also suggested" in lobby and "Suggested by Bo, Anna" in lobby

    anna.post(f"/lobbies/{code}/start")
    shown = game_ids(anna.get(f"/lobbies/{code}").text)
    assert len(shown) == 3 and shown[-1] == extra  # 2 automatic + 1 suggested


def test_suggesting_a_top_game_marks_it_once(admin, device):
    code, (anna, _) = setup(admin, device)
    top = game_ids_from_lobby(anna, code)
    suggest(anna, code, top[0])
    lobby = anna.get(f"/lobbies/{code}").text
    assert "Also suggested" not in lobby
    assert lobby.count("Suggested by Anna") == 1
    anna.post(f"/lobbies/{code}/start")
    assert len(game_ids(anna.get(f"/lobbies/{code}").text)) == 2


def game_ids_from_lobby(phone, code):
    page = phone.get(f"/lobbies/{code}").text
    return [int(v) for v in re.findall(r'<a href="/games/(\d+)"><strong>', page)]


def test_refused_suggestions(admin, app, device):
    code, (anna, _) = setup(admin, device)
    page = anna.get(f"/lobbies/{code}/games").text
    huge = game_id(page, "Huge")
    assert suggest(anna, code, huge).url.query == b"done=doesnt_fit"
    assert suggest(anna, code, 999).url.query == b"done=unknown"
    outsider = person(device, "Dan")
    other = game_id(page, "Game 5")
    assert suggest(outsider, code, other).url.query == b"done=not_member"
    assert "Suggest Game" not in outsider.get(f"/lobbies/{code}/games").text
    assert "Also suggested" not in anna.get(f"/lobbies/{code}").text


def test_withdraw_before_the_vote_only(admin, device):
    code, (anna, bo) = setup(admin, device)
    page = anna.get(f"/lobbies/{code}/games").text
    first, second = game_id(page, "Game 4"), game_id(page, "Game 5")
    suggest(anna, code, first)
    response = anna.post(f"/lobbies/{code}/withdraw", data={"game": str(first), "back": ""})
    assert response.url.query == b"done=withdrawn"
    assert "Also suggested" not in anna.get(f"/lobbies/{code}").text
    suggest(anna, code, second)
    anna.post(f"/lobbies/{code}/start")
    response = anna.post(f"/lobbies/{code}/withdraw", data={"game": str(second), "back": ""})
    assert response.url.query == b"done=not_withdrawn"
    assert second in game_ids(anna.get(f"/lobbies/{code}").text)


def test_suggesting_during_a_vote(admin, app, device):
    code, (anna, bo) = setup(admin, device)
    anna.post(f"/lobbies/{code}/start")
    round_one = game_ids(anna.get(f"/lobbies/{code}").text)
    page = bo.get(f"/lobbies/{code}/games").text
    assert page.count("Already in the vote") == 2
    extra = game_id(page, "Game 5")
    before = lobby_row(app, code)["version"]
    suggest(bo, code, extra)
    assert lobby_row(app, code)["version"] == before + 1
    assert game_ids(anna.get(f"/lobbies/{code}").text) == [*round_one, extra]

    for phone in (anna, bo):
        vote(app, phone, code, "none")
    page = bo.get(f"/lobbies/{code}/games").text
    assert page.count("Was already in an earlier round") == 3
    assert suggest(bo, code, round_one[0]).url.query == b"done=shown_before"
    assert extra not in game_ids(anna.get(f"/lobbies/{code}").text)


def test_vote_again_forgets_suggestions(admin, app, device):
    code, (anna, bo) = setup(admin, device)
    page = anna.get(f"/lobbies/{code}/games").text
    suggest(bo, code, game_id(page, "Game 5"))
    anna.post(f"/lobbies/{code}/start")
    shown = game_ids(anna.get(f"/lobbies/{code}").text)
    for phone in (anna, bo):
        vote(app, phone, code, str(shown[0]))
    assert suggest(bo, code, game_id(page, "Game 4")).url.query == b"done=finished"
    anna.post(f"/lobbies/{code}/again")
    assert "Also suggested" not in anna.get(f"/lobbies/{code}").text


def test_unknown_lobby_list(device):
    assert device().get("/lobbies/ZZZZ/games").status_code == 404


def test_back_cannot_leave_the_site(admin, device):
    code, (anna, _) = setup(admin, device)
    page = anna.get(f"/lobbies/{code}/games").text
    response = suggest(anna, code, game_id(page, "Game 5"), back="//evil.example/&x=1")
    assert response.url.host == "testserver"
    assert response.url.path == f"/lobbies/{code}/games"


def test_notes_for_refused_features(admin, device):
    add(admin, title="Dice game", min_players="1", tag="1")
    anna = person(device, "Anna", **{"trait-3": "-1"})
    code = open_lobby(anna)
    page = anna.get(f"/lobbies/{code}/games").text
    assert "like “Dice”" in page


def test_pages_keep_the_search(admin, device, monkeypatch):
    from casa_ludica import lobbies  # noqa: PLC0415

    monkeypatch.setattr(lobbies, "PAGE_SIZE", 3)
    code, (anna, _) = setup(admin, device)
    page = anna.get(f"/lobbies/{code}/games?q=game&sort=title").text
    assert re.findall(r"<strong>(Game \d)</strong>", page) == ["Game 0", "Game 1", "Game 2"]
    assert "Page 1 of 2" in page and 'href="?q=game&amp;sort=title&amp;page=2"' in page
    second = anna.get(f"/lobbies/{code}/games?q=game&sort=title&page=2").text
    assert re.findall(r"<strong>(Game \d)</strong>", second) == ["Game 3", "Game 4", "Game 5"]
    assert 'start="4"' in second
    for far in ("99", "99999", "9" * 30):
        assert "Page 2 of 2" in anna.get(f"/lobbies/{code}/games?q=game&sort=title&page={far}").text
    for odd in ("0", "-1", "abc"):
        assert "Page 1 of 2" in anna.get(f"/lobbies/{code}/games?q=game&sort=title&page={odd}").text
    response = suggest(anna, code, game_id(second, "Game 5"), back="q=game&sort=title&page=2")
    assert response.url.query == b"q=game&sort=title&page=2&done=suggested"


def test_suggestions_leave_with_their_author_before_the_vote(admin, device):
    code, (anna, bo) = setup(admin, device)
    page = bo.get(f"/lobbies/{code}/games").text
    suggest(bo, code, game_id(page, "Game 5"))
    bo.post(f"/lobbies/{code}/leave")
    assert "Also suggested" not in anna.get(f"/lobbies/{code}").text


def test_suggesting_without_a_profile(admin, device):
    code, (anna, _) = setup(admin, device)
    page = anna.get(f"/lobbies/{code}/games").text
    assert suggest(device(), code, game_id(page, "Game 5")).url.query == b"done=not_member"


def test_sorted_by_a_level_with_its_value(admin, device):
    """A level sorts the lobby's games too, each showing its value; unrated games last, ties by
    title; the sort stays in the links back from suggesting (D108)."""
    for title, complexity in (("Light", "1"), ("Heavy", "4"), ("Also light", "1")):
        add(admin, title=title, min_players="1", max_players="6", **{"trait-13": complexity})
    add(admin, title="Plain", min_players="1", max_players="6", **{"unrated-13": "1"})
    anna = person(device, "Anna")
    code = open_lobby(anna)
    found = r'<a href="/games/\d+"><strong>(.*?)</strong>'
    page = anna.get(f"/lobbies/{code}/games?sort=complexity").text
    assert re.findall(found, page) == ["Heavy", "Also light", "Light", "Plain"]
    assert "Complexity: 4 / 5" in page and "Complexity: Not rated" in page
    page = anna.get(f"/lobbies/{code}/games?sort=complexity&order=asc").text
    assert re.findall(found, page) == ["Also light", "Light", "Heavy", "Plain"]
    assert 'value="sort=complexity&amp;order=asc"' in page  # where suggesting comes back to
    assert "Complexity:" not in anna.get(f"/lobbies/{code}/games").text  # only when sorted by it
