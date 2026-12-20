import re
from contextlib import closing

import pytest
from test_games import add


def names(page, kind_heading):
    part = page.split(f"<h2>{kind_heading}</h2>")[1].split("</ol>")[0]
    return re.findall(r"<strong>(.*?)</strong>", part)


def test_trait_pages_need_the_admin(device):
    phone = device()
    for path in ("/admin/traits", "/admin/traits/new", "/admin/traits/1", "/admin/tags"):
        assert phone.get(path).url.path == "/admin"
    assert phone.post("/admin/traits/1/delete").url.path == "/admin"
    assert phone.post("/admin/tags/1/delete").url.path == "/admin"


def test_list_shows_features_and_levels_in_order(admin):
    page = admin.get("/admin/traits").text
    assert names(page, "What the game has")[:2] == ["Dice", "Cards"]
    assert "Complexity" in names(page, "How much of it")


def test_edit_names_explanations_and_tags(admin, device):
    form = admin.get("/admin/traits/3").text  # dice
    assert 'value="1" checked><span>Dice Rolling</span>' in form
    response = admin.post(
        "/admin/traits/3",
        data={
            "name_de": "Würfel ",
            "name_en": "Dice   games",
            "description_de": "Es wird gewürfelt.",
            "description_en": "You roll dice.",
            "tag": ["1", "21"],  # Dice Rolling, Push Your Luck
            "new_tags": "Roll and Write",
        },
    )
    assert response.url.path == "/admin/traits"
    phone = device()
    phone.post("/profiles", data={"name": "Bo"})
    page = phone.get("/me").text
    assert "Dice games" in page and "You roll dice." in page
    add(admin, new_tags="Roll and Write")
    assert "Counts as: Dice games" in device().get("/games/1").text


def test_new_feature_and_level(admin, device):
    admin.post(
        "/admin/traits",
        data={
            "kind": "feature",
            "name_de": "Arbeiter",
            "name_en": "Worker placement",
            "description_de": "",
            "description_en": "",
            "new_tags": "Worker Placement",
        },
    )
    admin.post(
        "/admin/traits",
        data={
            "kind": "level",
            "name_de": "Ärger",
            "name_en": "Annoyance",
            "description_de": "",
            "description_en": "",
        },
    )
    page = admin.get("/admin/traits").text
    assert names(page, "What the game has")[-1] == "Worker placement"
    assert names(page, "How much of it")[-1] == "Annoyance"
    phone = device()
    phone.post("/profiles", data={"name": "Bo"})
    me = phone.get("/me").text
    assert "<legend>Worker placement</legend>" in me
    assert 'aria-label="Annoyance"' in me
    add(admin, new_tags="Worker Placement")
    assert "Counts as: Worker placement" in device().get("/games/1").text


@pytest.mark.parametrize(
    "changes",
    [
        {"name_de": ""},
        {"name_en": "x" * 41},
        {"description_en": "y" * 201},
        {"name_de": "a\x07"},
        {"new_tags": "\n".join(f"t{n}" for n in range(21))},
    ],
)
def test_unusable_trait_input_is_refused(admin, changes):
    data = {
        "name_de": "Würfel",
        "name_en": "Dice",
        "description_de": "",
        "description_en": "",
        "tag": "1",
        **changes,
    }
    response = admin.post("/admin/traits/3", data=data)
    assert response.status_code == 422
    assert 'value="1" checked>' in response.text


def test_move_swaps_neighbours_of_the_same_kind(admin):
    admin.post("/admin/traits/4/move", data={"direction": "up"})  # cards above dice
    page = admin.get("/admin/traits").text
    assert names(page, "What the game has")[:2] == ["Cards", "Dice"]
    first = names(page, "What the game has")[0]
    admin.post("/admin/traits/4/move", data={"direction": "up"})  # already first: no change
    assert names(admin.get("/admin/traits").text, "What the game has")[0] == first
    assert 'aria-label="Move “Cards” up" disabled' in admin.get("/admin/traits").text


def test_delete_trait_takes_preferences_and_values_along(admin, device):
    phone = device()
    phone.post("/profiles", data={"name": "Bo"})
    phone.post("/me", data={"trait-3": "4", "level-1": "2"})
    add(admin, **{"trait-1": "3"})
    page = admin.get("/admin/traits/1/delete").text  # luck
    assert "Preferences of 1 profiles and values of 1 games" in page
    admin.post("/admin/traits/1/delete")
    assert "Luck" not in admin.get("/admin/traits").text
    assert 'name="level-1"' not in phone.get("/me").text
    assert phone.get("/suggest?players=2").status_code == 200


def test_complexity_cannot_be_deleted(admin):
    assert "Complexity stays" in admin.get("/admin/traits/13/delete").text
    admin.post("/admin/traits/13/delete")
    assert "Complexity" in admin.get("/admin/traits").text


def test_tags_rename_merge_and_delete(admin, device):
    add(admin, title="A", new_tags="Dice rollling")  # typo, a new tag
    add(admin, title="B", tag="1")
    page = admin.get("/admin/tags").text
    assert "Dice rollling" in page and "1 game<" in page
    typo = re.search(
        r'action="/admin/tags/(\d+)">\s*<input name="name" value="Dice rollling"', page
    )
    admin.post(f"/admin/tags/{typo.group(1)}", data={"name": "Dice  Rolling"})  # merges into 1
    page = admin.get("/admin/tags?saved=merged").text
    assert "Merged." in page and "Dice rollling" not in page
    assert "Counts as: Dice" in device().get("/games/1").text
    admin.post("/admin/tags/1", data={"name": "Dice Rolling (BGG)"})
    assert "Dice Rolling (BGG)</li>" in device().get("/games/2").text
    assert admin.post("/admin/tags/1", data={"name": " "}).url.query == b"saved=error"
    assert "disappears from 2 games" in admin.get("/admin/tags/1/delete").text
    admin.post("/admin/tags/1/delete")
    assert "Counts as" not in device().get("/games/2").text


def test_review_followups(admin, device):
    assert admin.get("/admin/tags?saved=foo").status_code == 200
    assert admin.get("/admin/tags?saved=games").status_code == 200
    add(admin, title="One", tag="2")
    assert "1 game ·" in admin.get("/admin/tags").text
    assert "1 games keep their tags" in admin.get("/admin/traits/4/delete").text
    assert admin.post("/admin/tags/9999", data={"name": "x"}).url.query == b""
    response = admin.post(
        "/admin/traits",
        data={
            "kind": "feature",
            "name_de": "würfel",
            "name_en": "Other",
            "description_de": "",
            "description_en": "",
        },
    )
    assert response.status_code == 422 and "already exists" in response.text
    admin.post(
        "/admin/traits",
        data={
            "kind": "level",
            "name_de": "Ärger",
            "name_en": "Ärger",
            "description_de": "",
            "description_en": "",
        },
    )


def test_duplicate_names_ignore_umlaut_case(admin):
    # "Glück" (luck) is in the starting list
    form = {"kind": "level", "description_de": "", "description_en": ""}
    response = admin.post("/admin/traits", data={**form, "name_de": "GLÜCK", "name_en": "Other"})
    assert response.status_code == 422


def test_saving_a_feature_keeps_its_main_tag(app, admin):
    """D111: the form used to drop the main-tag mark of every tag it kept."""
    from casa_ludica import db  # noqa: PLC0415

    def main_tags():
        with closing(db.connect(app.state.database)) as database:
            return database.execute(
                "SELECT tag_id FROM feature_tags WHERE trait_id = 3 AND is_primary"
            ).fetchall()

    assert [row[0] for row in main_tags()] == [1]  # dice: Dice Rolling
    admin.post(
        "/admin/traits/3",
        data={"name_de": "Würfel", "name_en": "Dice", "tag": ["1", "21"]},
    )
    assert [row[0] for row in main_tags()] == [1]
    admin.post("/admin/traits/3", data={"name_de": "Würfel", "name_en": "Dice", "tag": ["21"]})
    assert main_tags() == []  # left out: no longer the main tag
