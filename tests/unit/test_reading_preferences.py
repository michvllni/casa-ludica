"""The admin reads anyone's answers, on the profile's page and through the API (D131)."""

import re

from test_api import api, key  # noqa: F401  (fixtures)
from test_lobbies import person

from casa_ludica import db

ANSWERS = {"trait-3": "2", "trait-4": "1", "trait-6": "-1", "level-1": "2", "minutes": "90"}


def traits(app):
    connection = db.connect(app.state.database)
    rows = connection.execute("SELECT id, slug, name_en, kind FROM traits").fetchall()
    connection.close()
    return {row["id"]: row for row in rows}


def answers_section(page):
    return re.search(r'<dl class="profile-answers">(.*?)</dl>', page, re.S).group(1)


def test_the_admin_sees_the_answers_read_only(app, device, admin):
    person(device, "Anna", **ANSWERS)
    person(device, "Bo")
    names = {n: traits(app)[n]["name_en"] for n in (1, 3, 4, 6)}

    page = admin.get("/admin/profiles/1").text
    section = answers_section(page)
    assert re.search(rf"<dt>Must have</dt>\s*<dd>{re.escape(names[3])}</dd>", section)
    assert re.search(rf"<dt>I like it</dt>\s*<dd>{re.escape(names[4])}</dd>", section)
    assert re.search(rf"<dt>No thanks</dt>\s*<dd>{re.escape(names[6])}</dd>", section)
    assert f"{names[1]} 2/5" in section
    assert "90 min" in section
    assert 'name="trait-' not in page and 'name="level-' not in page  # nothing to change here

    empty = answers_section(admin.get("/admin/profiles/2").text)
    assert empty.count("<dd>none</dd>") == 3
    assert "Don&#39;t care" in empty and "Any" in empty


def test_the_longest_length_shows_as_open_ended(device, admin):
    person(device, "Anna", minutes="180")
    assert "180+ min" in answers_section(admin.get("/admin/profiles/1").text)


def test_visitors_and_other_profiles_cannot_read_them(device):
    person(device, "Anna", **ANSWERS)
    bo = person(device, "Bo")
    assert bo.get("/admin/profiles/1").url.path == "/admin"
    assert device().get("/admin/profiles/1").url.path == "/admin"  # no profile at all


def test_in_german(device, admin):
    person(device, "Anna", **{**ANSWERS, "minutes": "75"})
    admin.headers["accept-language"] = "de"
    section = answers_section(admin.get("/admin/profiles/1").text)
    assert "<dt>Unbedingt</dt>" in section and "<dt>Nein danke</dt>" in section
    assert "keine" not in section  # every group has an answer
    assert "2/5" in section and "75 Min." in section


def test_through_the_api(app, api, device):  # noqa: F811
    person(device, "Anna", **ANSWERS)
    known = traits(app)
    answer = api.get("/api/v1/profiles/anna")
    assert answer.status_code == 200
    body = answer.json()
    assert {k: body[k] for k in ("name", "guest", "birth_date", "age")} == {
        "name": "Anna",
        "guest": False,
        "birth_date": None,
        "age": None,
    }
    preferences = body["preferences"]
    features = {row["slug"] for row in known.values() if row["kind"] == "feature"}
    levels = {row["slug"] for row in known.values() if row["kind"] == "level"}
    assert set(preferences["features"]) == features  # every feature, don't care included
    assert set(preferences["levels"]) == levels
    assert preferences["features"][known[3]["slug"]] == "must"
    assert preferences["features"][known[4]["slug"]] == "like"
    assert preferences["features"][known[6]["slug"]] == "no_thanks"
    others = set(features) - {known[n]["slug"] for n in (3, 4, 6)}
    assert {preferences["features"][slug] for slug in others} == {"dont_care"}
    assert preferences["levels"][known[1]["slug"]] == 2
    assert [v for k, v in preferences["levels"].items() if k != known[1]["slug"]] == [None] * (
        len(levels) - 1
    )
    assert preferences["minutes"] == 90

    person(device, "Bo")
    assert api.get("/api/v1/profiles/Bo").json()["preferences"]["minutes"] is None
    assert api.get("/api/v1/profiles/Nobody").status_code == 404
    assert device().get("/api/v1/profiles/Anna").status_code == 401
