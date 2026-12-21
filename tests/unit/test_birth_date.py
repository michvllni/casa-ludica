"""A profile's date of birth fills the age limit where none is typed in (D124)."""

import json
import re
from datetime import date

import pytest
from test_api import api, key  # noqa: F401  (fixtures)
from test_games import add
from test_lobbies import open_lobby, person
from test_suggest import suggested
from test_welcome import ANSWERS

from casa_ludica import db
from casa_ludica.players import age


def years_ago(years):
    """A date of birth for someone exactly that old today."""
    return date(date.today().year - years, 1, 1).isoformat()


def birth_date(app, name):
    connection = db.connect(app.state.database)
    row = connection.execute("SELECT birth_date FROM profiles WHERE name = ?", (name,)).fetchone()
    connection.close()
    return row["birth_date"]


def test_age_counts_full_years():
    today = date(2026, 12, 21)
    assert age(None, today) is None
    assert age("2016-12-21", today) == 10  # birthday today
    assert age("2016-12-22", today) == 9  # tomorrow
    assert age("2008-02-29", date(2026, 2, 28)) == 17
    assert age("2008-02-29", date(2026, 3, 1)) == 18


def test_saved_on_the_me_page(app, device):
    phone = person(device, "Anna")
    page = phone.get("/me").text
    assert 'name="birth_date" type="date"' in page
    assert f'max="{date.today().isoformat()}"' in page
    phone.post("/me", data={"birth_date": "2015-12-18", "trait-3": "1"})
    assert birth_date(app, "Anna") == "2015-12-18"
    assert 'value="2015-12-18"' in phone.get("/me").text
    # A post without the field keeps it
    phone.post("/me", data={"trait-3": "-1"})
    assert birth_date(app, "Anna") == "2015-12-18"
    # Empty removes it
    phone.post("/me", data={"birth_date": ""})
    assert birth_date(app, "Anna") is None


@pytest.mark.parametrize(
    "wrong", ["1899-12-31", "2999-01-01", "2015-02-30", "18.12.2015", "20151218", "x"]
)
def test_a_wrong_date_is_the_only_thing_not_saved(app, device, wrong):
    phone = person(device, "Anna")
    phone.post("/me", data={"birth_date": "2015-12-18"})
    response = phone.post("/me", data={"birth_date": wrong, "trait-3": "1", "minutes": "60"})
    assert response.url.path == "/me"
    assert "The date of birth wasn&#39;t saved, everything else was." in response.text
    assert 'role="alert" id="birth-error"' in response.text
    assert birth_date(app, "Anna") == "2015-12-18"  # the one before stays
    assert 'name="trait-3" value="1" checked' in response.text
    assert 'name="minutes" min="0" max="180" step="15" value="60"' in response.text


def test_the_youngest_players_age_limits_suggestions(admin, device):
    add(admin, title="Kids game", min_age="6")
    add(admin, title="Grown-up game", min_age="12")
    add(admin, title="No age game", min_age="0")
    kid = person(device, "Kid")
    kid.post("/me", data={"birth_date": years_ago(7)})
    grown = person(device, "Grown")
    grown.post("/me", data={"birth_date": years_ago(40)})
    person(device, "Unknown")  # no date of birth: doesn't count

    adults = grown.get("/suggest?p=2&p=3&players=3&count=20").text
    assert set(suggested(adults)) == {"Kids game", "Grown-up game", "No age game"}
    assert 'placeholder="40"' not in adults  # adults set no limit
    with_kid = grown.get("/suggest?p=1&p=2&p=3&players=3&count=20").text
    assert set(suggested(with_kid)) == {"Kids game", "No age game"}
    assert (
        'name="age" type="number" inputmode="numeric" min="0" max="99" value="" placeholder="7"'
        in with_kid
    )
    # An age typed in wins, also a higher one
    typed = grown.get("/suggest?p=1&p=2&players=3&count=20&age=14").text
    assert set(suggested(typed)) == {"Kids game", "Grown-up game", "No age game"}
    assert 'value="14" placeholder' not in typed
    # Something that isn't an age: the youngest player's counts, and the field says so
    nonsense = grown.get("/suggest?p=1&p=2&players=3&count=20&age=abc").text
    assert set(suggested(nonsense)) == {"Kids game", "No age game"}
    assert re.search(r'name="age"[^>]*value="abc"[^>]*placeholder="7"', nonsense)


def test_the_youngest_members_age_limits_the_lobby(admin, device):
    add(admin, title="Kids game", min_age="6")
    add(admin, title="Grown-up game", min_age="12")
    host = person(device, "Host")
    host.post("/me", data={"birth_date": years_ago(40)})
    code = open_lobby(host, players="3", count="5")
    page = host.get(f"/lobbies/{code}").text
    assert "(youngest player)" not in page
    assert "Grown-up game" in page

    kid = person(device, "Kid")
    kid.post("/me", data={"birth_date": years_ago(8)})
    kid.post(f"/lobbies/{code}/join")
    page = host.get(f"/lobbies/{code}").text
    assert "age 8+ (youngest player)" in page
    assert re.search(r'name="age"[^>]*value=""[^>]*placeholder="8"', page)
    assert "Kids game" in page and "Grown-up game" not in page.split("member-list")[0]
    # A set age wins and is shown as before
    host.post(f"/lobbies/{code}/settings", data={"players": "3", "age": "12", "count": "5"})
    page = host.get(f"/lobbies/{code}").text
    assert "age 12+" in page and "(youngest player)" not in page


def test_from_the_welcome_link(app, device):
    phone = device()
    answers = {**ANSWERS, "b": "2015-12-18"}
    phone.post("/welcome", data={"answers": json.dumps(answers), "name": "Anna"})
    assert birth_date(app, "Anna") == "2015-12-18"
    for wrong in ("2999-01-01", "18.12.2015", 2015, None):
        phone = device()
        name = f"B{wrong}".replace(".", "")[:20]
        phone.post("/welcome", data={"answers": json.dumps({**ANSWERS, "b": wrong}), "name": name})
        assert birth_date(app, name) is None
    # Into one's own profile: a link without a date keeps the one there
    phone = device()
    phone.post("/profiles", data={"name": "Cleo"})
    phone.post("/me", data={"birth_date": "2010-05-05"})
    phone.post("/welcome", data={"answers": json.dumps(ANSWERS), "into": "mine"})
    assert birth_date(app, "Cleo") == "2010-05-05"
    phone.post("/welcome", data={"answers": json.dumps(answers), "into": "mine"})
    assert birth_date(app, "Cleo") == "2015-12-18"


def test_the_admin_sets_it(app, admin, device):
    person(device, "Kid")
    page = admin.get("/admin/profiles/1").text
    assert 'name="birth_date" type="date"' in page
    form = {"action": "birth_date", "birth_date": years_ago(9)}
    response = admin.post("/admin/profiles/1", data=form)
    assert response.url.path == "/admin/profiles/1"
    assert "9 years." in response.text
    assert birth_date(app, "Kid") == years_ago(9)
    response = admin.post("/admin/profiles/1", data={"action": "birth_date", "birth_date": "x"})
    assert "Please give a date of birth" in response.text
    assert birth_date(app, "Kid") == years_ago(9)
    admin.post("/admin/profiles/1", data={"action": "birth_date", "birth_date": ""})
    assert birth_date(app, "Kid") is None
    # Not for visitors
    assert device().post("/admin/profiles/1", data=form).url.path == "/admin"
    assert birth_date(app, "Kid") is None


def test_through_the_api(app, api, device):  # noqa: F811
    person(device, "Kid")
    assert api.get("/api/v1/profiles").json() == [
        {"name": "Kid", "guest": False, "birth_date": None, "age": None}
    ]
    changed = api.patch("/api/v1/profiles/kid", json={"birth_date": years_ago(6)})
    assert changed.status_code == 200
    assert changed.json() == {"name": "Kid", "guest": False, "birth_date": years_ago(6), "age": 6}
    assert api.patch("/api/v1/profiles/Kid", json={}).json()["age"] == 6  # nothing given
    for wrong in ("2999-01-01", "18.12.2015", 2015):
        assert api.patch("/api/v1/profiles/Kid", json={"birth_date": wrong}).status_code == 422
    assert api.patch("/api/v1/profiles/Nobody", json={"birth_date": None}).status_code == 422
    assert api.patch("/api/v1/profiles/Kid", json={"nope": 1}).status_code == 422
    assert api.patch("/api/v1/profiles/Kid", json={"birth_date": None}).json()["age"] is None
    assert device().get("/api/v1/profiles").status_code == 401


def test_others_never_see_the_date(admin, device):
    """Only the age shows, as the limit; the date only on one's own Me page and for the admin."""
    add(admin, title="Kids game", min_age="6")
    kid = person(device, "Kid")
    kid.post("/me", data={"birth_date": "2016-03-14"})
    host = person(device, "Host")
    code = open_lobby(host, players="3")
    kid.post(f"/lobbies/{code}/join")
    visitor = device()
    for client, path in [
        (visitor, "/"),
        (visitor, "/profiles"),
        (host, f"/lobbies/{code}"),
        (host, f"/lobbies/{code}/live"),
        (host, f"/lobbies/{code}/games"),
        (host, "/suggest?p=1&p=2"),
        (host, "/games"),
    ]:
        page = client.get(path).text
        assert "2016-03-14" not in page and "14.3.2016" not in page, path
