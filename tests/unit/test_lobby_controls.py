"""The host counts a round early and closes the lobby in sight; admins close any lobby (D132)."""

import re

from test_lobbies import open_lobby, person
from test_voting import end_round, game_ids, lobby_row, setup, vote


def end_form(page):
    return re.search(r'<form class="host-actions".*?</form>', page, re.S).group(0)


def test_the_host_counts_the_votes_before_everyone_voted(admin, app, device):
    code, (anna, bo, cleo) = setup(admin, device)
    anna.post(f"/lobbies/{code}/start")
    form = end_form(anna.get(f"/lobbies/{code}").text)
    assert "disabled" in form and "Possible once someone has voted" in form
    assert "data-confirm" not in form
    assert "host-actions" not in bo.get(f"/lobbies/{code}").text  # only the host has it

    shown = game_ids(bo.get(f"/lobbies/{code}").text)
    vote(app, bo, code, str(shown[1]))
    form = end_form(anna.get(f"/lobbies/{code}").text)
    assert "disabled" not in form and "Count the votes now" in form
    assert 'data-confirm="Only 1 of 3 has voted. Count the votes anyway?"' in form
    # The live part, which replaces it on open pages, carries the same question
    assert "Only 1 of 3 has voted." in anna.get(f"/lobbies/{code}/live").text
    vote(app, cleo, code, str(shown[1]))
    assert "Only 2 of 3 have voted." in end_form(anna.get(f"/lobbies/{code}").text)
    assert "Counts the votes cast so far" in form

    end_round(app, bo, code)  # not the host: nothing happens
    assert lobby_row(app, code)["state"] == "voting"
    end_round(app, anna, code)
    row = lobby_row(app, code)
    assert (row["state"], row["winner_id"], row["outcome"]) == ("done", shown[1], "votes")


def test_in_german(admin, app, device):
    code, (anna, bo, _) = setup(admin, device)
    anna.post(f"/lobbies/{code}/start")
    vote(app, bo, code, "none")
    anna.headers["accept-language"] = "de"
    anna.post("/language", data={"language": "de", "next": "/"})
    form = end_form(anna.get(f"/lobbies/{code}").text)
    assert "Jetzt auswerten" in form and "Erst 1 von 3 hat abgestimmt." in form


def close_form(page):
    found = re.search(r'<form class="close-lobby".*?</form>', page, re.S)
    return found and found.group(0)


def test_the_host_closes_the_lobby_in_sight(device):
    anna = person(device, "Anna")
    code = open_lobby(anna)
    bo = person(device, "Bo")
    bo.post(f"/lobbies/{code}/join")
    page = anna.get(f"/lobbies/{code}").text
    form = close_form(page)
    assert form and "Ends the lobby for everyone" in form
    settings = page.split('<details class="lobby-settings">')[1].split("</details>")[0]
    assert "/close" not in settings  # no longer folded away
    assert close_form(bo.get(f"/lobbies/{code}").text) is None
    bo.post(f"/lobbies/{code}/close")
    assert bo.get(f"/lobbies/{code}").status_code == 200
    anna.post(f"/lobbies/{code}/close")
    assert bo.get(f"/lobbies/{code}").status_code == 404


def test_an_admin_closes_any_lobby(admin, device):
    anna = person(device, "Anna")
    code = open_lobby(anna)
    assert device().post(f"/lobbies/{code}/close").status_code == 200  # a visitor: nothing
    assert anna.get(f"/lobbies/{code}").status_code == 200

    form = close_form(admin.get(f"/lobbies/{code}").text)
    assert form and "As the admin you can end any lobby" in form
    response = admin.post(f"/lobbies/{code}/close")
    assert response.url.path == "/lobbies"
    assert anna.get(f"/lobbies/{code}").status_code == 404
    assert code not in anna.get("/lobbies").text


def test_closing_during_a_vote_ends_it_for_everyone(admin, app, device):
    code, (anna, bo, _) = setup(admin, device)
    anna.post(f"/lobbies/{code}/start")
    admin.post(f"/lobbies/{code}/close")
    assert lobby_row(app, code)["state"] == "closed"
    assert bo.get(f"/lobbies/{code}").status_code == 404
