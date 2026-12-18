import re

from test_games import add
from test_lobbies import open_lobby, person
from test_voting import game_ids, lobby_row, vote


def finished_lobby(admin, app, device, people=("Anna", "Bo")):
    for n in range(3):
        add(admin, title=f"Game {n}", min_players="1", max_players="6")
    phones = [person(device, name) for name in people]
    code = open_lobby(phones[0], count="2")
    for phone in phones[1:]:
        phone.post(f"/lobbies/{code}/join")
    phones[0].post(f"/lobbies/{code}/start")
    shown = game_ids(phones[0].get(f"/lobbies/{code}").text)
    for phone in phones:
        vote(app, phone, code, str(shown[0]))
    return code, phones, shown[0]


def test_host_logs_the_play_once(admin, app, device):
    code, (anna, bo), winner = finished_lobby(admin, app, device)
    assert "We&#39;re playing it" not in bo.get(f"/lobbies/{code}").text
    bo.post(f"/lobbies/{code}/played")
    assert lobby_row(app, code)["play_id"] is None
    anna.post(f"/lobbies/{code}/played")
    anna.post(f"/lobbies/{code}/played")
    play_id = lobby_row(app, code)["play_id"]
    assert play_id
    page = bo.get(f"/lobbies/{code}").text
    assert "Logged as played on" in page and "How was it?" in page
    assert 'stars" aria-pressed="true"' not in page
    game = bo.get(f"/games/{winner}").text
    assert re.search(r"Played once, on \d{1,2} [A-Z][a-z]+ 20\d\d\.", game)
    assert "stars on average" not in game and "of 5 stars" not in game


def test_rating_and_my_plays(admin, app, device):
    code, (anna, bo), winner = finished_lobby(admin, app, device)
    anna.post(f"/lobbies/{code}/played")
    play_id = lobby_row(app, code)["play_id"]
    response = bo.post(f"/plays/{play_id}/rate", data={"stars": "4", "back": f"/lobbies/{code}"})
    assert response.url.path == f"/lobbies/{code}"
    assert 'aria-label="4 of 5 stars" aria-pressed="true"' in response.text
    anna.post(f"/plays/{play_id}/rate", data={"stars": "5", "back": "https://evil.example"})
    plays = anna.get("/me/plays").text
    assert "Game" in plays and "With Bo" in plays
    assert 'aria-label="5 of 5 stars" aria-pressed="true"' in plays
    game = anna.get(f"/games/{winner}").text
    assert "4.5 of 5 stars on average (2 ratings)" in game
    for bad in ("0", "6", "x", ""):
        bo.post(f"/plays/{play_id}/rate", data={"stars": bad})
    outsider = person(device, "Cleo")
    outsider.post(f"/plays/{play_id}/rate", data={"stars": "1"})
    assert "4.5 of 5 stars" in anna.get(f"/games/{winner}").text
    assert "No plays yet" in outsider.get("/me/plays").text


def test_history_changes_the_ranking(admin, app, device):
    code, (anna, bo), winner = finished_lobby(admin, app, device)
    anna.post(f"/lobbies/{code}/played")
    play_id = lobby_row(app, code)["play_id"]
    page = anna.get("/suggest?p=1&p=2&sent=1&count=3").text
    assert "Played recently by Anna, Bo" in page
    assert re.findall(r"<strong>(Game \d)</strong>", page)[-1] == f"Game {winner - 1}"
    # Two weeks later, the ratings still count but the game no longer gives way
    from casa_ludica import db  # noqa: PLC0415

    for phone in (anna, bo):
        phone.post(f"/plays/{play_id}/rate", data={"stars": "5"})
    connection = db.connect(app.state.database)
    with connection:
        connection.execute("UPDATE plays SET played_on = date('now', '-15 days')")
    connection.close()
    page = anna.get("/suggest?p=1&p=2&sent=1&count=3").text
    assert "Played recently" not in page
    assert re.findall(r"<strong>(Game \d)</strong>", page)[0] == f"Game {winner - 1}"


def test_vote_again_allows_a_new_play(admin, app, device):
    code, (anna, bo), _ = finished_lobby(admin, app, device)
    anna.post(f"/lobbies/{code}/played")
    anna.post(f"/lobbies/{code}/again")
    assert lobby_row(app, code)["play_id"] is None


def test_my_plays_needs_a_profile(device):
    assert device().get("/me/plays").url.path == "/"


def test_dates_in_german(admin, app, device):
    code, (anna, bo), winner = finished_lobby(admin, app, device)
    anna.post(f"/lobbies/{code}/played")
    anna.post("/language", data={"language": "de", "next": "/me/plays"})
    assert re.search(r"<small>\d{1,2}\.\d{1,2}\.20\d\d</small>", anna.get("/me/plays").text)
