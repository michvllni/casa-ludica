import re

import pytest

from casa_ludica import db, profiles


def create(client, name, pin=""):
    return client.post("/profiles", data={"name": name, "pin": pin})


def rating(page, trait):
    """The chosen answer for a feature: "like", "no" or "" for don't care (D105)."""
    value = re.search(rf'name="trait-{trait}" value="(-?\d)" checked', page)[1]
    return {"2": "must", "1": "like", "-1": "no", "0": ""}[value]


def minutes(page):
    return int(re.search(r'name="minutes"[^>]* value="(\d+)"', page)[1])


def test_new_profile_is_remembered_and_can_be_left(device):
    phone = device()
    assert create(phone, "  Anna   Maria ").url.path == "/me"
    assert "Hello Anna Maria!" in phone.get("/").text
    phone.post("/leave")
    assert "Who are you?" in phone.get("/").text


@pytest.mark.parametrize(
    "name", ["", "   ", "x" * 31, "a\x00b", "\u200d", "a\u202eb", "An\u200dna", "\u3164"]
)
def test_bad_names_are_refused(device, name):
    assert create(device(), name).status_code == 422


def test_emoji_names_are_allowed(device):
    phone = device()
    family = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
    create(phone, family)
    assert f"Hello {family}!" in phone.get("/").text


# The second one is "Änne" written with a separate accent character
@pytest.mark.parametrize("same_name", ["änne", "A\u0308nne"])
def test_names_are_unique_regardless_of_case_and_encoding(device, same_name):
    create(device(), "Änne")
    response = create(device(), same_name)
    assert response.status_code == 422
    assert "already taken" in response.text


def test_names_are_escaped(device):
    phone = device()
    create(phone, "<b>Bo</b>")
    assert "<b>Bo" not in phone.get("/").text


@pytest.mark.parametrize("pin", ["123", "123456789", "12a4", "١٢٣٤"])
def test_bad_pins_are_refused(device, pin):
    phone = device()
    assert create(phone, "Bo", pin).status_code == 422
    create(phone, "Bo")
    assert phone.post("/me/pin", data={"pin": pin}).status_code == 422


def test_profile_without_pin_opens_on_another_device(device):
    create(device(), "Bo")
    other = device()
    other.post("/profiles/1/enter")
    assert "Hello Bo!" in other.get("/").text


def test_pin_is_required_and_not_stored_in_clear(app, device):
    create(device(), "Bo", "4711")
    other = device()
    assert other.post("/profiles/1/enter").status_code == 403
    assert other.post("/profiles/1/enter", data={"pin": "0000"}).status_code == 403
    assert "Who are you?" in other.get("/").text
    other.post("/profiles/1/enter", data={"pin": "4711"})
    assert "Hello Bo!" in other.get("/").text

    connection = db.connect(app.state.database)
    stored = connection.execute("SELECT pin_hash FROM profiles").fetchone()[0]
    connection.close()
    assert "4711" not in stored.split("$")


def test_pin_guessing_is_limited_per_profile(device):
    create(device(), "Bo", "4711")
    create(device(), "Cleo", "1234")
    for _ in range(5):
        assert device().post("/profiles/1/enter", data={"pin": "0000"}).status_code == 403
    assert device().post("/profiles/1/enter", data={"pin": "4711"}).status_code == 429
    assert device().post("/profiles/2/enter", data={"pin": "1234"}).status_code == 200


def test_changing_the_pin_signs_out_other_devices(device):
    phone, tablet = device(), device()
    create(phone, "Bo")
    tablet.post("/profiles/1/enter")
    phone.post("/me/pin", data={"pin": "4711"})
    assert "Hello Bo!" in phone.get("/").text
    assert "Who are you?" in tablet.get("/").text

    phone.post("/me/pin", data={"action": "remove"})
    tablet.post("/profiles/1/enter")
    assert "Hello Bo!" in tablet.get("/").text


def level(page, trait):
    """The slider's value: -1 for no thanks, 0 when the player doesn't mind (D105, D106)."""
    return int(re.search(rf'name="level-{trait}"[^>]* value="([^"]*)"', page)[1])


def saved_levels(app):
    connection = db.connect(app.state.database)
    rows = connection.execute(
        "SELECT slug, level FROM level_preferences JOIN traits ON traits.id = trait_id"
    ).fetchall()
    connection.close()
    return dict(rows)


def test_levels_are_saved_and_can_be_cleared(app, device):
    phone = device()
    create(phone, "Bo")
    page = phone.get("/me").text
    assert level(page, 1) == 0  # luck: don't care
    assert 'name="trait-1"' not in page  # levels are not features
    phone.post("/me", data={"level-1": "1", "level-13": "2"})
    page = phone.get("/me").text
    assert (level(page, 1), level(page, 13)) == (1, 2)
    assert saved_levels(app) == {"luck": 1, "complexity": 2}
    phone.post("/me", data={"level-1": "-1"})  # no "no thanks" for levels (D115): ignored
    assert saved_levels(app) == {"luck": 1, "complexity": 2}
    assert 'min="0" max="5"' in phone.get("/me").text
    phone.post("/me", data={"level-1": "0", "level-13": "2"})
    page = phone.get("/me").text
    assert (level(page, 1), level(page, 13)) == (0, 2)
    assert saved_levels(app) == {"complexity": 2}  # don't care is no row


def test_preferences_are_saved_per_profile(device):
    anna, bo = device(), device()
    create(anna, "Anna")
    create(bo, "Bo")
    form = {"trait-3": "1", "trait-4": "-1", "minutes": "90"}
    anna.post("/me", data=form)

    page = anna.get("/me").text
    assert [rating(page, n) for n in (3, 4, 6)] == ["like", "no", ""]
    assert minutes(page) == 90
    page = bo.get("/me").text
    assert [rating(page, n) for n in (3, 4)] == ["", ""]

    anna.post("/me", data={"trait-3": "2", "trait-4": "1", "trait-6": "-1", "minutes": "0"})
    page = anna.get("/me").text
    assert [rating(page, n) for n in (3, 4, 6)] == ["must", "like", "no"]
    assert page.count('value="2"') >= 4  # "Unbedingt" on every feature (D130)
    assert minutes(page) == 0


@pytest.mark.parametrize("score", ["5.5", "-2", "-0.5", "2.5", "6", "nan", "1e0", "", "no", "3.0"])
def test_scores_outside_the_slider_are_ignored(device, score):
    phone = device()
    create(phone, "Bo")
    phone.post("/me", data={"trait-3": "1", "level-1": "3"})
    assert phone.post("/me", data={"trait-3": score, "level-1": score}).status_code == 200
    page = phone.get("/me").text
    assert rating(page, 3) == "like"
    assert level(page, 1) == 3


@pytest.mark.parametrize("method, path", [("GET", "/me"), ("POST", "/me"), ("POST", "/me/pin")])
def test_own_pages_need_a_profile(device, method, path):
    assert device().request(method, path).url.path == "/"


def test_unknown_profile_leads_home(device):
    assert device().get("/profiles/99/enter").url.path == "/"
    assert device().post("/profiles/99/enter").url.path == "/"


def test_session_cookie_is_protected(device):
    phone = device()
    phone.base_url = "https://testserver"
    phone.follow_redirects = False
    cookie = create(phone, "Bo").headers["set-cookie"].lower()
    assert all(flag in cookie for flag in ("httponly", "samesite=lax", "secure"))


def test_pin_must_be_entered_again_after_a_failed_creation(device):
    create(device(), "Bo")
    assert "enter your PIN again" in create(device(), "Bo", "4711").text
    assert "enter your PIN again" not in create(device(), "Bo").text


def test_pin_changed_during_login_keeps_the_device_out(device, monkeypatch):
    owner, other = device(), device()
    create(owner, "Bo", "4711")
    check = profiles.verify_secret

    def owner_changes_pin_meanwhile(pin, stored):
        result = check(pin, stored)
        owner.post("/me/pin", data={"pin": "9999"})
        return result

    monkeypatch.setattr(profiles, "verify_secret", owner_changes_pin_meanwhile)
    other.post("/profiles/1/enter", data={"pin": "4711"})
    assert "Who are you?" in other.get("/").text
    assert "Hello Bo!" in owner.get("/").text


@pytest.mark.parametrize(
    "headers",
    [
        {"sec-fetch-site": "cross-site"},
        {"sec-fetch-site": "same-site"},
        {"origin": "https://evil.example"},
        {"origin": "null"},
    ],
)
def test_other_sites_cannot_submit_forms(device, headers):
    create(device(), "Bo")
    phone = device()
    assert phone.post("/profiles/1/enter", headers=headers).status_code == 403
    assert "Who are you?" in phone.get("/").text


@pytest.mark.parametrize(
    "headers", [{"sec-fetch-site": "same-origin"}, {"origin": "http://testserver"}]
)
def test_own_forms_are_accepted(device, headers):
    create(device(), "Bo")
    phone = device()
    phone.post("/profiles/1/enter", headers=headers)
    assert "Hello Bo!" in phone.get("/").text


def test_huge_profile_id_is_refused(device):
    path = "/profiles/99999999999999999999/enter"
    assert device().get(path).status_code == 422
    assert device().post(path).status_code == 422


def test_reopening_a_form_address_shows_a_page(device):
    assert device().get("/profiles").url.path == "/profiles/new"
    assert device().get("/leave").url.path == "/"
    assert device().get("/language").url.path == "/"


@pytest.mark.parametrize(
    "value, label", [("0", "Any"), ("15", "15 min"), ("45", "45 min"), ("180", "180+ min")]
)
def test_game_length_is_shown_without_script(device, value, label):
    phone = device()
    create(phone, "Bo")
    page = phone.post("/me", data={"minutes": value}).text
    assert minutes(page) == int(value)
    assert f'aria-hidden="true">{label}</span>' in page


@pytest.mark.parametrize("value", ["20", "195", "-15", "x", "015"])
def test_game_lengths_outside_the_slider_mean_any(device, value):
    phone = device()
    create(phone, "Bo")
    assert minutes(phone.post("/me", data={"minutes": value}).text) == 0


def test_a_must_have_is_a_like_with_a_cost_when_missing(app, device):
    """D130: players load "Unbedingt" as a like and as a must have."""
    from casa_ludica import players

    phone = device()
    create(phone, "Mia")
    phone.post("/me", data={"trait-3": "2", "trait-4": "1"})
    connection = db.connect(app.state.database)
    slugs = dict(connection.execute("SELECT id, slug FROM traits WHERE id IN (3, 4)").fetchall())
    mia = connection.execute("SELECT id FROM profiles WHERE name = 'Mia'").fetchone()[0]
    [player] = players.load_players(connection, [mia])
    connection.close()
    assert player.likes == {slugs[3], slugs[4]}
    assert player.musts == {slugs[3]}
