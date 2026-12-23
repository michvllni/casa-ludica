import json

from casa_ludica import db

ANSWERS = {
    "v": 1,
    "n": "Anna",
    "f": {"dice": 1, "bluffing": -1, "cards": 2, "theme": 0, "unknown": 1, "risk": 3},
    "l": {"complexity": 3, "luck": None, "communication": -1},  # -1: an older link (D115)
    "m": 90,
}


def saved(app, name):
    connection = db.connect(app.state.database)
    profile = connection.execute("SELECT * FROM profiles WHERE name = ?", (name,)).fetchone()
    features = {
        row["slug"]: row["choice"]
        for row in connection.execute(
            "SELECT slug, choice FROM preferences JOIN traits ON traits.id = trait_id"
            " WHERE profile_id = ?",
            (profile["id"],),
        )
    }
    levels = {
        row["slug"]: row["level"]
        for row in connection.execute(
            "SELECT slug, level FROM level_preferences JOIN traits ON traits.id = trait_id"
            " WHERE profile_id = ?",
            (profile["id"],),
        )
    }
    connection.close()
    return profile, features, levels


def test_answers_from_the_link_make_a_guest_profile(app, device):
    phone = device()
    page = phone.get("/welcome").text
    assert "This page opens with the link" in page
    response = phone.post("/welcome", data={"answers": json.dumps(ANSWERS), "name": "Anna"})
    assert response.url.path == "/me" and "Saved" in response.text
    profile, features, levels = saved(app, "Anna")
    assert profile["is_guest"] == 1 and profile["preferred_minutes"] == 90
    assert features == {"dice": 1, "bluffing": -1, "cards": 2}  # 2: must have (D130)
    assert levels == {"complexity": 3, "communication": 1}  # very little
    # This device now uses the profile
    assert phone.get("/me").url.path == "/me"  # not sent to choose a profile


def test_a_taken_name_keeps_the_answers(app, device):
    device().post("/profiles", data={"name": "Anna"})
    phone = device()
    response = phone.post("/welcome", data={"answers": json.dumps(ANSWERS), "name": "anna"})
    assert response.status_code == 422
    assert "already taken" in response.text
    assert "&#34;dice&#34;: 1" in response.text  # the answers stay in the form
    assert "data-no-answers hidden" in response.text
    phone.post("/welcome", data={"answers": json.dumps(ANSWERS), "name": "Anna B."})
    assert saved(app, "Anna B.")[1]["dice"] == 1


def test_answers_can_go_into_the_profile_already_used(app, device):
    phone = device()
    phone.post("/profiles", data={"name": "Bo"})
    phone.post("/me", data={"level-1": "3", "trait-3": "1", "minutes": "30"})
    page = phone.get("/welcome").text
    assert "This device already uses the profile “Bo”." in page
    response = phone.post(
        "/welcome", data={"answers": json.dumps(ANSWERS), "name": "Anna", "into": "mine"}
    )
    assert response.url.path == "/me"
    profile, features, levels = saved(app, "Bo")
    assert profile["is_guest"] == 0
    assert features["dice"] == 1
    # Only what the link answers changes: luck and the length stay as Bo set them
    assert levels == {"luck": 3, "complexity": 3, "communication": 1}
    assert profile["preferred_minutes"] == 90
    # Without a profile on the device, "into" makes a new one
    other = device()
    other.post("/welcome", data={"answers": json.dumps(ANSWERS), "name": "Cy", "into": "mine"})
    assert saved(app, "Cy")[0]["is_guest"] == 1


def test_broken_answers_are_refused(app, device):
    phone = device()
    for answers in ("", "{", "[]", '{"v": 2}', "x" * 6000):
        response = phone.post("/welcome", data={"answers": answers, "name": "Anna"})
        assert response.status_code == 422
        assert "The link is incomplete" in response.text
        assert 'name="answers" value=""' in response.text  # not sent back to fail again
    # A whole number too large for a float is just not an answer
    huge = {"v": 1, "f": {"dice": int("1" + "0" * 400)}, "m": int("9" * 400)}
    phone.post("/welcome", data={"answers": json.dumps(huge), "name": "Huge"})
    assert saved(app, "Huge")[1] == {}
    odd = {"v": 1, "f": {"dice": 4, "cards": True, "theme": "1"}, "l": "x", "m": "90"}
    phone.post("/welcome", data={"answers": json.dumps(odd), "name": "Anna"})
    profile, features, levels = saved(app, "Anna")
    assert features == {} and levels == {} and profile["preferred_minutes"] is None
    assert phone.post("/welcome", data={"answers": json.dumps(ANSWERS)}).status_code == 422


def test_only_whole_answers_count(app, device):
    """Features are 1 or -1, levels -1 or 1 to 5 (D105, D106); anything else is left out."""
    answers = {
        "v": 1,
        "f": {"dice": 1, "bluffing": -1, "cards": 0, "theme": -2, "conflict": True},
        "l": {"luck": -1, "planning": 0, "complexity": 2.5, "fast": -2, "communication": 5},
    }
    device().post("/welcome", data={"answers": json.dumps(answers), "name": "Bo"})
    _, features, levels = saved(app, "Bo")
    assert features == {"dice": 1, "bluffing": -1}
    assert levels == {"luck": 1, "communication": 5}  # an older link's -1 is 1 (D115)


def test_only_version_one_as_a_number(device):
    for version in (True, 1.0, "1"):
        answers = json.dumps({**ANSWERS, "v": version})
        response = device().post("/welcome", data={"answers": answers, "name": "Vera"})
        assert response.status_code == 422


def test_large_forms_are_refused_before_reading(device):
    """D109: the answers are under 5000 characters; 64 KB is plenty, not 25 MB."""
    response = device().post("/welcome", data={"answers": "x" * 70_000, "name": "Big"})
    assert response.status_code == 413


def test_new_profiles_per_address_are_limited(app, device):
    """D109: a script can't fill the list of profiles, whichever way it makes them."""
    from test_lobbies import open_lobby, person  # noqa: PLC0415

    code = open_lobby(person(device, "Host"))  # the first of the 20
    answers = json.dumps(ANSWERS)
    for n in range(19):
        response = device().post(
            "/welcome", data={"answers": answers, "name": f"Bot {n}"}, follow_redirects=False
        )
        assert response.status_code == 303
    for path, data in (
        ("/welcome", {"answers": answers, "name": "Bot more"}),
        ("/profiles", {"name": "Bot more"}),
        (f"/lobbies/{code}/guest", {"name": "Bot more"}),
    ):
        response = device().post(path, data=data)
        assert response.status_code == 422
        assert "Many profiles were just made from here" in response.text
    # A taken name doesn't count: it says so, not that there were too many
    assert "This name is already taken" in device().post("/profiles", data={"name": "Bot 3"}).text
