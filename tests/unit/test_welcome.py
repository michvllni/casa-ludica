import json

from casa_ludica import db

ANSWERS = {
    "v": 1,
    "n": "Anna",
    "f": {"dice": 4, "bluffing": "no", "cards": 2.5, "unknown": 5},
    "l": {"complexity": 2.5, "luck": None},
    "m": 90,
}


def saved(app, name):
    connection = db.connect(app.state.database)
    profile = connection.execute("SELECT * FROM profiles WHERE name = ?", (name,)).fetchone()
    features = {
        row["slug"]: (row["score"], row["no_thanks"])
        for row in connection.execute(
            "SELECT slug, score, no_thanks FROM preferences JOIN traits ON traits.id = trait_id"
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
    assert features == {"dice": (5.0, 0), "bluffing": (0.0, 1), "cards": (5.0, 0)}  # a like is 5
    assert levels == {"complexity": 2.5}
    # This device now uses the profile
    assert phone.get("/me").url.path == "/me"  # not sent to choose a profile


def test_a_taken_name_keeps_the_answers(app, device):
    device().post("/profiles", data={"name": "Anna"})
    phone = device()
    response = phone.post("/welcome", data={"answers": json.dumps(ANSWERS), "name": "anna"})
    assert response.status_code == 422
    assert "already taken" in response.text
    assert "&#34;dice&#34;: 4" in response.text  # the answers stay in the form
    assert "data-no-answers hidden" in response.text
    phone.post("/welcome", data={"answers": json.dumps(ANSWERS), "name": "Anna B."})
    assert saved(app, "Anna B.")[1]["dice"] == (5.0, 0)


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
    assert features["dice"] == (5.0, 0)
    # Only what the link answers changes: luck and the length stay as Bo set them
    assert levels == {"luck": 3.0, "complexity": 2.5}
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
    odd = {"v": 1, "f": {"dice": 4.2, "cards": True, "board": "5"}, "l": "x", "m": "90"}
    phone.post("/welcome", data={"answers": json.dumps(odd), "name": "Anna"})
    profile, features, levels = saved(app, "Anna")
    assert features == {} and levels == {} and profile["preferred_minutes"] is None
    assert phone.post("/welcome", data={"answers": json.dumps(ANSWERS)}).status_code == 422
