import re

from test_games import add
from test_lobbies import open_lobby, person


def lobby_row(app, code):
    from casa_ludica import db  # noqa: PLC0415

    connection = db.connect(app.state.database)
    try:
        return dict(connection.execute("SELECT * FROM lobbies WHERE code = ?", (code,)).fetchone())
    finally:
        connection.close()


def vote(app, phone, code, game):
    """Votes from a page showing the current round."""
    round_ = lobby_row(app, code)["round"]
    return phone.post(f"/lobbies/{code}/vote", data={"game": game, "round": str(round_)})


def end_round(app, phone, code):
    round_ = lobby_row(app, code)["round"]
    return phone.post(f"/lobbies/{code}/end-round", data={"round": str(round_)})


def titles(page):
    return re.findall(r'<a href="/games/\d+"><strong>(.*?)</strong>', page)


def game_ids(page):
    return [int(v) for v in re.findall(r'name="game" value="(\d+)"', page)]


def setup(admin, device, count=2, games=6, people=("Anna", "Bo", "Cleo")):
    for n in range(games):
        add(admin, title=f"Game {n}", min_players="1", max_players="6")
    phones = [person(device, name) for name in people]
    code = open_lobby(phones[0], count=str(count))
    for phone in phones[1:]:
        phone.post(f"/lobbies/{code}/join")
    return code, phones


def test_only_the_host_starts(admin, app, device):
    code, (anna, bo, _) = setup(admin, device)
    assert "Start the vote" not in bo.get(f"/lobbies/{code}").text
    bo.post(f"/lobbies/{code}/start")
    assert lobby_row(app, code)["state"] == "open"
    anna.post(f"/lobbies/{code}/start")
    row = lobby_row(app, code)
    assert (row["state"], row["round"]) == ("voting", 1)
    page = bo.get(f"/lobbies/{code}").text
    assert "Round 1 of 3" in page
    assert len(game_ids(page)) == 2


def test_majority_wins_when_everyone_voted(admin, app, device):
    code, (anna, bo, cleo) = setup(admin, device)
    anna.post(f"/lobbies/{code}/start")
    first, second = game_ids(anna.get(f"/lobbies/{code}").text)
    vote(app, anna, code, str(second))
    vote(app, bo, code, str(first))
    vote(app, bo, code, str(second))  # changed mind
    page = cleo.get(f"/lobbies/{code}").text
    assert "2 of 3 have voted." in page
    assert page.count('class="voted"') == 2
    vote(app, cleo, code, "none")
    row = lobby_row(app, code)
    assert (row["state"], row["winner_id"], row["outcome"]) == ("done", second, "votes")
    page = cleo.get(f"/lobbies/{code}").text
    assert "re playing:" in page and "Most votes." in page


def test_ties_go_to_the_better_match(admin, app, device):
    code, (anna, bo) = setup(admin, device, people=("Anna", "Bo"))
    anna.post(f"/lobbies/{code}/start")
    first, second = game_ids(anna.get(f"/lobbies/{code}").text)
    vote(app, anna, code, str(second))
    vote(app, bo, code, str(first))
    assert lobby_row(app, code)["winner_id"] == first


def test_half_nothing_brings_new_games_then_best_so_far(admin, app, device):
    code, (anna, bo) = setup(admin, device, people=("Anna", "Bo"))
    anna.post(f"/lobbies/{code}/start")
    round_one = game_ids(anna.get(f"/lobbies/{code}").text)
    vote(app, anna, code, str(round_one[1]))
    vote(app, bo, code, "none")  # half: next round
    page = bo.get(f"/lobbies/{code}").text
    assert "Round 2 of 3" in page and "At least half of you wanted none" in page
    round_two = game_ids(page)
    assert len(round_two) == 2 and not set(round_two) & set(round_one)
    for phone in (anna, bo):
        vote(app, phone, code, "none")
    round_three = game_ids(anna.get(f"/lobbies/{code}").text)
    assert not set(round_three) & set(round_one + round_two)
    for phone in (anna, bo):
        vote(app, phone, code, "none")
    row = lobby_row(app, code)
    # The only game that got a vote, back in round one
    assert (row["state"], row["winner_id"], row["outcome"]) == ("done", round_one[1], "last_round")


def test_running_out_of_games(admin, app, device):
    code, (anna, bo) = setup(admin, device, games=3, people=("Anna", "Bo"))
    anna.post(f"/lobbies/{code}/start")
    for phone in (anna, bo):
        vote(app, phone, code, "none")
    assert len(game_ids(anna.get(f"/lobbies/{code}").text)) == 1  # the one game left
    for phone in (anna, bo):
        vote(app, phone, code, "none")
    row = lobby_row(app, code)
    assert (row["state"], row["outcome"]) == ("done", "no_more_games")
    assert row["winner_id"] is not None  # nobody voted for a game: the best match


def test_votes_need_membership_and_a_game_of_the_round(admin, app, device):
    code, (anna, bo) = setup(admin, device, people=("Anna", "Bo"))
    anna.post(f"/lobbies/{code}/start")
    shown = game_ids(anna.get(f"/lobbies/{code}").text)
    outsider = person(device, "Dan")
    vote(app, outsider, code, str(shown[0]))
    other = next(n for n in range(1, 8) if n not in shown)
    for value in (str(other), "abc", "9" * 30, ""):
        vote(app, anna, code, value)
    assert "0 of 2 have voted." in anna.get(f"/lobbies/{code}").text


def test_host_ends_a_round_early_and_leaving_completes_it(admin, app, device):
    code, (anna, bo, cleo) = setup(admin, device)
    anna.post(f"/lobbies/{code}/start")
    end_round(app, anna, code)  # nobody voted yet: nothing happens
    assert lobby_row(app, code)["state"] == "voting"
    shown = game_ids(anna.get(f"/lobbies/{code}").text)
    vote(app, bo, code, str(shown[0]))
    vote(app, cleo, code, str(shown[1]))
    cleo.post(f"/lobbies/{code}/leave")  # Cleo's vote goes with her
    assert "1 of 2 have voted." in anna.get(f"/lobbies/{code}").text
    vote(app, anna, code, str(shown[1]))
    # Bo and Anna voted 1 : 1; the tie goes to the better match, the first game
    row = lobby_row(app, code)
    assert (row["state"], row["winner_id"]) == ("done", shown[0])


def test_settings_wait_and_vote_again(admin, app, device):
    code, (anna, bo) = setup(admin, device, people=("Anna", "Bo"))
    anna.post(f"/lobbies/{code}/start")
    anna.post(f"/lobbies/{code}/settings", data={"count": "5"})
    assert lobby_row(app, code)["suggestion_count"] == 2
    assert "once you vote again" in anna.get(f"/lobbies/{code}").text
    shown = game_ids(anna.get(f"/lobbies/{code}").text)
    for phone in (anna, bo):
        vote(app, phone, code, str(shown[0]))
    assert lobby_row(app, code)["state"] == "done"
    bo.post(f"/lobbies/{code}/again")
    assert lobby_row(app, code)["state"] == "done"
    anna.post(f"/lobbies/{code}/again")
    row = lobby_row(app, code)
    assert (row["state"], row["round"], row["winner_id"]) == ("open", 0, None)
    assert "Start the vote" in anna.get(f"/lobbies/{code}").text


def test_nothing_fits(admin, app, device):
    add(admin, title="Long", min_players="1", min_minutes="120", max_minutes="120")
    anna = person(device, "Anna")
    code = open_lobby(anna, minutes="30")
    assert "Start the vote" not in anna.get(f"/lobbies/{code}").text
    response = anna.post(f"/lobbies/{code}/start")
    assert response.url.query == b"nothing=1"
    assert "nothing to vote on" in response.text
    assert lobby_row(app, code)["state"] == "open"


def test_deleted_winner(admin, app, device):
    code, (anna, bo) = setup(admin, device, people=("Anna", "Bo"))
    anna.post(f"/lobbies/{code}/start")
    shown = game_ids(anna.get(f"/lobbies/{code}").text)
    for phone in (anna, bo):
        vote(app, phone, code, str(shown[0]))
    admin.post(f"/admin/games/{shown[0]}/delete")
    page = anna.get(f"/lobbies/{code}").text
    assert "re playing:" in page and "a game that was deleted since" in page


def test_votes_from_an_old_page_are_refused(admin, app, device):
    code, (anna, bo) = setup(admin, device, people=("Anna", "Bo"))
    anna.post(f"/lobbies/{code}/start")
    for phone in (anna, bo):
        vote(app, phone, code, "none")
    assert lobby_row(app, code)["round"] == 2
    response = bo.post(f"/lobbies/{code}/vote", data={"game": "none", "round": "1"})
    assert response.url.query == b"stale=1" and "moved on" in response.text
    assert "0 of 2 have voted." in bo.get(f"/lobbies/{code}").text
    anna.post(f"/lobbies/{code}/end-round", data={"round": "1"})
    assert lobby_row(app, code)["round"] == 2
    anna.post(f"/lobbies/{code}/again")  # not finished: nothing happens
    assert lobby_row(app, code)["state"] == "voting"


def test_end_round_before_the_vote_shows_no_message(admin, app, device):
    code, (anna, _) = setup(admin, device, people=("Anna", "Bo"))
    response = anna.post(f"/lobbies/{code}/end-round", data={"round": "0"})
    assert response.url.query == b""


def test_deleting_a_profile_completes_the_round(admin, app, device):
    code, (anna, bo, cleo) = setup(admin, device)
    anna.post(f"/lobbies/{code}/start")
    shown = game_ids(anna.get(f"/lobbies/{code}").text)
    vote(app, anna, code, str(shown[0]))
    vote(app, bo, code, str(shown[0]))
    admin.post("/admin/profiles/3", data={"action": "delete"})
    row = lobby_row(app, code)
    assert (row["state"], row["winner_id"]) == ("done", shown[0])


def test_deleting_games_mid_vote(admin, app, device):
    code, (anna, bo) = setup(admin, device, people=("Anna", "Bo"))
    anna.post(f"/lobbies/{code}/start")
    shown = game_ids(anna.get(f"/lobbies/{code}").text)
    vote(app, anna, code, str(shown[0]))
    before = lobby_row(app, code)["version"]
    admin.post(f"/admin/games/{shown[0]}/delete")
    assert lobby_row(app, code)["version"] > before
    assert "0 of 2 have voted." in anna.get(f"/lobbies/{code}").text
    admin.post(f"/admin/games/{shown[1]}/delete")
    row = lobby_row(app, code)
    assert (row["state"], row["round"]) == ("voting", 1)
    refilled = game_ids(anna.get(f"/lobbies/{code}").text)
    assert len(refilled) == 2 and not set(refilled) & set(shown)


def test_leaving_after_the_result_keeps_the_votes(admin, app, device):
    code, (anna, bo) = setup(admin, device, people=("Anna", "Bo"))
    anna.post(f"/lobbies/{code}/start")
    shown = game_ids(anna.get(f"/lobbies/{code}").text)
    for phone in (anna, bo):
        vote(app, phone, code, str(shown[0]))
    bo.post(f"/lobbies/{code}/leave")
    page = anna.get(f"/lobbies/{code}").text
    assert re.search(r"<li>Game \d: 2</li>", page)
