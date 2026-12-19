import io
import re
import struct

import pytest
from PIL import Image

from casa_ludica import admin as admin_module

GAME = {
    "title": "Catan",
    "min_players": "3",
    "max_players": "4",
    "min_minutes": "60",
    "max_minutes": "120",
    "min_age": "10",
    "description_de": "Handeln und bauen.",
    "description_en": "",
    "base_game_id": "",
}


def picture(size=(300, 200), kind="JPEG", **options):
    data = io.BytesIO()
    Image.new("RGB", size, "red").save(data, kind, **options)
    return data.getvalue()


def add(admin, photo=None, **changes):
    files = {"photo": ("box.jpg", photo)} if photo is not None else None
    return admin.post("/admin/games", data={**GAME, **changes}, files=files)


def cover_of(page):
    return re.search(r'class="cover" src="(/covers/[^"]+)"', page)[1]


def test_add_game_and_show_it_to_everyone(admin, device):
    response = add(admin, **{"trait-1": "2.5", "trait-2": "1", "unrated-2": "1"})
    assert response.url.path == "/games/1"
    page = device().get("/games/1").text
    for expected in ("Catan", "3–4 players", "60–120 min", "age 10+", "Handeln und bauen."):
        assert expected in page
    assert "Luck" in page and "2.5 out of 5" in page
    assert "Planning" not in page  # "not rated" wins over the slider (D86)
    assert "/admin/games/1" not in page
    assert "/admin/games/1" in admin.get("/games/1").text


def test_edit_keeps_everything_that_was_entered(admin):
    add(admin, photo=picture(), **{"trait-1": "2.5"})
    cover = cover_of(admin.get("/games/1").text)
    form = admin.get("/admin/games/1").text
    assert 'value="Catan"' in form and "Handeln und bauen." in form
    assert re.search(r'name="trait-1"[^>]* value="2.5"', form)

    admin.post("/admin/games/1", data={**GAME, "title": "Catan 2", "trait-1": "0"})
    page = admin.get("/games/1").text
    assert "Catan 2" in page and "2.5 out of 5" not in page
    assert cover_of(page) == cover


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"title": " "}, "Please enter a title"),
        ({"title": "x" * 121}, "Please enter a title"),
        ({"min_players": "5"}, "number of players"),
        ({"max_players": "100"}, "number of players"),
        ({"min_players": "0"}, "number of players"),
        ({"min_minutes": ""}, "playing time"),
        ({"min_minutes": "121"}, "playing time"),
        ({"max_minutes": "1.5"}, "playing time"),
        ({"min_age": "-1"}, "minimum age"),
        ({"description_de": "x" * 5001}, "5000 characters"),
        ({"base_game_id": "99"}, "base game"),
    ],
)
def test_mistakes_are_explained_and_input_is_kept(admin, changes, message):
    response = add(admin, **{"description_en": "My text", "trait-1": "3.5", **changes})
    assert response.status_code == 422
    assert message in response.text
    assert "My text" in response.text
    assert re.search(r'name="trait-1"[^>]* value="3.5"', response.text)
    assert "No games yet." in admin.get("/games").text


def test_minimum_age_is_optional(admin):
    add(admin, min_age="")
    assert "age" not in re.search(r'<p class="facts">.*?</p>', admin.get("/games/1").text, re.S)[0]


def test_photo_is_scaled_turned_and_stripped(app, admin):
    exif = Image.Exif()
    exif[0x0112] = 6  # turned by 90 degrees
    exif[0x010F] = "SecretPhone"
    add(admin, photo=picture((3000, 1500), exif=exif))
    response = admin.get(cover_of(admin.get("/games/1").text))
    assert response.headers["content-type"] == "image/jpeg"
    image = Image.open(io.BytesIO(response.content))
    assert image.size == (500, 1000)
    assert not image.getexif()
    assert b"SecretPhone" not in response.content


@pytest.mark.parametrize("kind", ["PNG", "WEBP"])
def test_other_photo_formats(admin, kind):
    assert add(admin, photo=picture(kind=kind)).url.path == "/games/1"


def damaged_png():
    data = bytearray(picture(kind="PNG"))
    start = data.find(b"IDAT")
    data[start - 4 : start] = struct.pack(">I", 20)  # wrong length
    return bytes(data)


def test_odd_metadata_does_not_spoil_a_turned_photo(admin):
    # Orientation "turned", plus a tag that holds text where a number belongs
    entries = [(0x0112, 3, 1, b"\x06\0"), (0x0128, 2, 2, b"a\0")]
    exif = b"Exif\0\0II*\0\x08\0\0\0" + struct.pack("<H", len(entries))
    for tag, kind, count, value in entries:
        exif += struct.pack("<HHI", tag, kind, count) + value.ljust(4, b"\0")
    add(admin, photo=picture((300, 200), exif=exif + b"\0" * 4))
    response = admin.get(cover_of(admin.get("/games/1").text))
    assert Image.open(io.BytesIO(response.content)).size == (200, 300)


@pytest.mark.parametrize("orientation", range(1, 9))
def test_every_camera_position_ends_upright(admin, orientation):
    # The stored picture has a blue corner that belongs at the top left
    upright = Image.new("RGB", (60, 40), "red")
    upright.paste("blue", (0, 0, 20, 20))
    undo = {2: 0, 3: 3, 4: 1, 5: 5, 6: 2, 7: 6, 8: 4}.get(orientation)
    stored = upright if undo is None else upright.transpose(Image.Transpose(undo))
    exif = Image.Exif()
    exif[0x0112] = orientation
    data = io.BytesIO()
    stored.save(data, "JPEG", exif=exif, quality=95)
    add(admin, photo=data.getvalue())
    response = admin.get(cover_of(admin.get("/games/1").text))
    result = Image.open(io.BytesIO(response.content))
    assert result.size == (60, 40)
    red, _, blue = result.getpixel((8, 8))
    assert blue > 200 > red


@pytest.mark.parametrize(
    "photo", [b"no picture", b"", picture()[:200], picture(kind="GIF"), damaged_png()]
)
def test_unusable_photos_are_refused(app, admin, photo):
    response = add(admin, photo=photo)
    assert response.status_code == 422
    assert "could not be used" in response.text
    assert "choose the photo again" in response.text
    assert list(app.state.covers.iterdir()) == []


def test_huge_pictures_are_refused(admin, monkeypatch):
    monkeypatch.setattr("casa_ludica.covers.MAX_PIXELS", 100)
    assert add(admin, photo=picture()).status_code == 422


def test_huge_uploads_are_refused(admin, monkeypatch):
    monkeypatch.setattr("casa_ludica.web.MAX_UPLOAD", 1000)
    assert add(admin, photo=b"x" * 2000).status_code == 413


def test_old_photo_files_are_removed(app, admin):
    files = app.state.covers.iterdir
    add(admin, photo=picture())
    first = cover_of(admin.get("/games/1").text)
    admin.post("/admin/games/1", data=GAME, files={"photo": ("b.jpg", picture((50, 50)))})
    assert cover_of(admin.get("/games/1").text) != first
    assert len(list(files())) == 1
    admin.post("/admin/games/1", data={**GAME, "title": ""}, files={"photo": ("b.jpg", picture())})
    assert len(list(files())) == 1
    admin.post("/admin/games/1", data={**GAME, "remove_photo": "1"})
    assert list(files()) == []
    admin.post("/admin/games/1", data=GAME, files={"photo": ("b.jpg", picture())})
    admin.post("/admin/games/1/delete")
    assert list(files()) == []
    assert "No games yet." in admin.get("/games").text


def test_expansions_belong_to_a_base_game(admin):
    add(admin)
    add(admin, title="Seafarers", base_game_id="1", max_players="6")
    assert "Seafarers" not in admin.get("/games").text
    assert "Seafarers" in admin.get("/games/1").text
    assert "Expansion for Catan" in admin.get("/games/2").text

    # No chains: neither under an expansion, nor the base itself becoming one, nor under itself
    assert add(admin, title="Third", base_game_id="2").status_code == 422
    add(admin, title="Azul")
    for base in ("1", "3"):
        response = admin.post("/admin/games/1", data={**GAME, "base_game_id": base})
        assert response.status_code == 422

    # The base can't be deleted while it has expansions
    assert "Seafarers" in admin.post("/admin/games/1/delete").text
    assert "Catan" in admin.get("/games").text
    admin.post("/admin/games/2/delete")
    admin.post("/admin/games/1/delete")
    assert "Catan" not in admin.get("/games").text


def test_games_are_sorted_like_in_a_dictionary(admin):
    for title in ("Zooloretto", "Ökolopoly", "azul", "Ohanami"):
        add(admin, title=title)
    titles = re.findall(r"<strong>(.*?)</strong>", admin.get("/games").text)
    assert titles == ["azul", "Ohanami", "Ökolopoly", "Zooloretto"]


def test_unknown_games_lead_to_the_list(admin):
    for path in ("/games/9", "/admin/games/9", "/admin/games/9/delete"):
        assert admin.get(path).url.path == "/games"
    assert admin.post("/admin/games/9", data=GAME).url.path == "/games"


def during_photo_processing(monkeypatch, action):
    """Run something from another device while a photo is being processed."""
    save = admin_module.save_cover

    def save_and_interfere(*arguments):
        monkeypatch.setattr(admin_module, "save_cover", save)
        action()
        return save(*arguments)

    monkeypatch.setattr(admin_module, "save_cover", save_and_interfere)


def test_two_photo_uploads_at_once_leave_one_file(app, admin, monkeypatch):
    add(admin, photo=picture())

    def upload():
        return admin.post("/admin/games/1", data=GAME, files={"photo": ("b.jpg", picture())})

    during_photo_processing(monkeypatch, upload)
    assert upload().status_code == 200
    files = [file.name for file in app.state.covers.iterdir()]
    assert [cover_of(admin.get("/games/1").text)] == [f"/covers/{name}" for name in files]


def test_saving_a_game_that_was_just_deleted(app, admin, monkeypatch):
    add(admin)
    during_photo_processing(monkeypatch, lambda: admin.post("/admin/games/1/delete"))
    response = admin.post("/admin/games/1", data=GAME, files={"photo": ("b.jpg", picture())})
    assert response.url.path == "/games"
    assert list(app.state.covers.iterdir()) == []


def test_tags_are_chosen_typed_and_shown(admin, device):
    form = admin.get("/admin/games/new").text
    assert 'value="1"><span>Dice Rolling</span>' in form
    add(
        admin,
        tag=["1", "3", "999"],
        new_tags="Worker Placement\n  Engine   Building \r\ndice rolling\n"
        "Deck, Bag, and Pool Building",
    )
    page = device().get("/games/1").text
    tags = re.findall(r"<li>([^<]+)</li>", page.split('class="tags"')[1].split("</ul>")[0])
    assert tags == [
        "Deck, Bag, and Pool Building",
        "Dice Rolling",
        "Engine Building",
        "Hand Management",
        "Worker Placement",
    ]
    assert "Counts as: Dice, Cards" in page
    form = admin.get("/admin/games/1").text
    assert re.search(r'value="\d+" checked><span>Engine Building</span>', form)

    admin.post("/admin/games/1", data={**GAME, "tag": "1"})
    page = device().get("/games/1").text
    assert "Hand Management</li>" not in page
    assert "Counts as: Dice<" in page


@pytest.mark.parametrize(
    "typed", ["x" * 61, "\n".join(f"tag {n}" for n in range(21)), "a\u200bb", "bell\x07"]
)
def test_unusable_new_tags_are_refused(admin, typed):
    response = add(admin, tag=["1", "99999999999999999999"], new_tags=typed)
    assert response.status_code == 422
    assert "At most 20 new tags" in response.text
    assert 'value="1" checked>' in response.text


def test_a_level_can_be_rated_zero_or_left_unrated(admin, device):
    add(admin, **{"trait-1": "0", "trait-2": "0", "unrated-2": "1"})
    page = device().get("/games/1").text
    assert "Luck" in page and "0 out of 5" in page  # rated: not at all
    assert "Planning" not in page
    form = admin.get("/admin/games/1").text
    luck = re.search(r'name="unrated-1"[^>]*>', form)[0]
    planning = re.search(r'name="unrated-2"[^>]*>', form)[0]
    assert "checked" not in luck and "checked" in planning
    # Unrated again: the value goes away
    admin.post("/admin/games/1", data={**GAME, "trait-1": "3", "unrated-1": "1"})
    assert "Luck" not in device().get("/games/1").text


def test_a_refused_form_keeps_what_was_rated(admin):
    form = admin.post(
        "/admin/games", data={**GAME, "title": "", "trait-1": "0", "trait-2": "3", "unrated-2": "1"}
    ).text
    luck = re.search(r'name="unrated-1"[^>]*>', form)[0]
    planning = re.search(r'name="unrated-2"[^>]*>', form)[0]
    assert "checked" not in luck and "checked" in planning


def test_the_form_marks_its_required_fields(admin):
    page = admin.get("/admin/games/new").text
    star = '<span class="required" aria-hidden="true">*</span>'
    assert page.count(star) == 6  # the explanation, the title and four numbers
    assert f"{star} Required" in page
    age = page[page.index("Minimum age (optional)") :]
    assert star not in age[: age.index('name="min_age"')]


def test_a_single_game_is_counted_as_one(admin):
    add(admin)
    assert '<p class="hint" role="status">1 game</p>' in admin.get("/games").text


def test_a_refused_game_lists_every_problem_by_field(admin):
    refused = add(admin, title="", min_players="5", max_players="2", max_minutes="99999")
    assert refused.status_code == 422
    page = refused.text
    assert "Not saved. Please check:" in page
    for field, text in (
        ("title", "Please enter a title"),
        ("max_players", "Please check the number of players"),
        ("max_minutes", "Please check the playing time"),
    ):
        assert f'<a href="#field-{field}">{text}' in page
        assert f'id="field-{field}"' in page
        assert f'aria-describedby="error-{field}"' in page
        assert (
            f'<span class="field-error" id="error-{field}" aria-hidden="true" data-problem>{text}'
            in page
        )
    # Fields without a problem aren't marked
    assert 'aria-describedby="error-min_players"' not in page
