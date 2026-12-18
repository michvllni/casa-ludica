from casa_ludica import db, demo


def test_demo_data_can_be_added_twice_and_ranked(tmp_path, app, device):
    path = tmp_path / "casa-ludica.db"
    demo.seed(path)
    demo.seed(path)
    connection = db.connect(path)
    games = connection.execute("SELECT count(*) FROM games").fetchone()[0]
    profiles = connection.execute("SELECT count(*) FROM profiles").fetchone()[0]
    assert (games, profiles) == (len(demo.GAMES) + 1, len(demo.PROFILES))
    page = device().get("/suggest?p=1&p=2&p=3&p=4&p=5&p=6&sent=1&count=20").text
    assert page.count('<a href="/games/') == 8  # all that fit 6 players
    assert "Below the line" in page


def test_with_demo_players_most_games_stay_above_the_line(tmp_path, app, device):
    demo.seed(tmp_path / "casa-ludica.db")
    page = device().get("/suggest?p=2&p=3&p=4&p=5&sent=1&count=20").text
    above = page.split("Below the line")[0] if "Below the line" in page else page
    assert above.count('<a href="/games/') >= 10
    assert "Clara: No thanks" in page  # she doesn't want direct conflict


def test_demo_games_have_board_tags(tmp_path, app, device):
    demo.seed(tmp_path / "casa-ludica.db")
    page = device().get("/games?f=board").text
    for title in ("Catan", "Carcassonne", "Zug um Zug", "Spirit Island"):
        assert f"<strong>{title}</strong>" in page
