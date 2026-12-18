import re

from test_games import GAME, add

DICE_ROLLING, CARD_GAME = "1", "2"  # tag ids from the migration


def suggested(page):
    return re.findall(r'<a href="/games/\d+"><strong>(.*?)</strong>', page)


def test_suggestions_follow_the_chosen_players(admin, device):
    add(admin, title="Dice game", tag=DICE_ROLLING)
    add(admin, title="Card game", tag=CARD_GAME)
    anna, bo = device(), device()
    anna.post("/profiles", data={"name": "Anna"})
    anna.post("/me", data={"trait-3": "5"})
    bo.post("/profiles", data={"name": "Bo"})
    bo.post("/me", data={"trait-4": "5", "trait-3": "0", "no-thanks-3": "1"})

    assert suggested(anna.get("/suggest?players=3").text) == ["Dice game", "Card game"]
    page = anna.get("/suggest?p=1&p=2&players=3").text
    assert suggested(page) == ["Card game", "Dice game"]
    assert "Bo doesn&#39;t like “Dice”." in page
    assert "Bo: No thanks" in page
    assert page.index("Card game") < page.index("Below the line") < page.index("Dice game")
    assert page.count('<li class="disliked">') == 1  # only the game below the line is marked
    assert '<ol class="suggestions" start="2">' in page
    assert "Suggestions for 3 players" in page


def test_limits_from_the_address(admin, device):
    add(admin, title="Long", min_minutes="90", max_minutes="120", min_age="12")
    add(admin, title="Short", min_minutes="15", max_minutes="20")
    phone = device()
    assert suggested(phone.get("/suggest?players=3&minutes=60").text) == ["Short"]
    assert suggested(phone.get("/suggest?players=3&age=10").text) == ["Short"]
    assert suggested(phone.get("/suggest").text) == []
    assert suggested(phone.get("/suggest?players=5").text) == []
    assert "No game fits" in phone.get("/suggest?players=5").text


def test_nonsense_in_the_address_is_ignored(admin, device):
    add(admin, min_players="2")
    page = device().get("/suggest?p=x&p=99&players=0&minutes=abc&age=-1&complexity=2.3").text
    assert suggested(page) == [GAME["title"]]


def test_expansion_for_more_players_is_named(admin, device):
    add(admin)
    add(admin, title="Big box", base_game_id="1", min_players="5", max_players="6")
    page = device().get("/suggest?players=6").text
    assert suggested(page) == ["Catan"]
    assert "With the expansion “Big box”" in page


def test_language_switch_keeps_the_question(device):
    phone = device()
    phone.follow_redirects = False
    page = phone.get("/suggest?players=3&minutes=60").text
    assert 'name="next" value="/suggest?players=3&amp;minutes=60"' in page


def test_nobody_ticked_stays_nobody(device):
    phone = device()
    phone.post("/profiles", data={"name": "Anna"})
    assert 'value="1" checked' in phone.get("/suggest").text
    assert 'value="1" checked' not in phone.get("/suggest?sent=1").text


def test_singular_and_fewer_seats(admin, device):
    add(admin, min_players="1")
    add(admin, title="Second", min_players="1")
    phone = device()
    page = phone.get("/suggest?players=1").text
    assert "Suggestions for 1 player<" in page
    assert "The percentage shows" in page
    add(admin, title="Third", min_players="1")
    add(admin, title="Fourth", min_players="1")
    assert "One more game fits as well." in phone.get("/suggest?players=1").text
    assert "2 more games fit" in phone.get("/suggest?players=1&count=2").text
    for name in ("Anna", "Bo", "Cleo"):
        device().post("/profiles", data={"name": name})
    assert "3 people are chosen, but fewer" in phone.get("/suggest?p=1&p=2&p=3&players=2").text


def test_percent_shows_the_match_even_when_disliked(admin, device):
    add(admin, min_players="1", tag=DICE_ROLLING)
    phone = device()
    phone.post("/profiles", data={"name": "Bo"})
    phone.post("/me", data={"trait-3": "0", "no-thanks-3": "1"})
    page = phone.get("/suggest?players=2").text
    assert re.search(r'class="score"[^>]*>50%<', page)


def test_number_of_suggestions(admin, device):
    for n in range(25):
        add(admin, title=f"Game {n:02}", min_players="1")
    phone = device()
    page = phone.get("/suggest").text
    assert len(suggested(page)) == 3
    assert 'name="count" type="number" inputmode="numeric" min="1" max="20" value="3"' in page
    assert len(suggested(phone.get("/suggest?count=7").text)) == 7
    assert len(suggested(phone.get("/suggest?count=20").text)) == 20
    assert len(suggested(phone.get("/suggest?count=21").text)) == 20
    assert len(suggested(phone.get("/suggest?count=0").text)) == 1
    for nonsense in ("x", "2.5", ""):
        assert len(suggested(phone.get(f"/suggest?count={nonsense}").text)) == 3


def test_preferred_levels_rank_games(admin, device):
    add(admin, title="Heavy", min_players="1", **{"trait-13": "4.5"})
    add(admin, title="Light", min_players="1", **{"trait-13": "1"})
    phone = device()
    phone.post("/profiles", data={"name": "Bo"})
    phone.post("/me", data={"level-13": "1"})
    assert suggested(phone.get("/suggest?players=2").text) == ["Light", "Heavy"]
    phone.post("/me", data={"level-13": "5"})
    assert suggested(phone.get("/suggest?players=2").text) == ["Heavy", "Light"]


def test_any_tag_of_a_refused_feature_puts_the_game_below_the_line(admin, device):
    add(admin, title="Hands", min_players="1", tag="3")  # Hand Management counts as cards
    add(admin, title="Plain", min_players="1")
    phone = device()
    phone.post("/profiles", data={"name": "Bo"})
    phone.post("/me", data={"trait-4": "0", "no-thanks-4": "1"})
    page = phone.get("/suggest?players=2").text
    assert suggested(page) == ["Plain", "Hands"]
    assert page.index("Plain") < page.index("Below the line") < page.index("Hands")


def test_count_with_a_decimal_point_and_all_below_the_line(admin, device):
    for n in range(5):
        add(admin, title=f"Dice {n}", min_players="1", tag=DICE_ROLLING)
    phone = device()
    phone.post("/profiles", data={"name": "Bo"})
    phone.post("/me", data={"trait-3": "0", "no-thanks-3": "1"})
    page = phone.get("/suggest?players=2&count=4.0").text
    assert len(suggested(page)) == 4
    assert '<ol class="suggestions"></ol>' not in "".join(page.split())
    assert page.index("Below the line") < page.index("Dice 0")
