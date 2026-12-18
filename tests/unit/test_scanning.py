import io

import pytest
from barcode_photo import barcode_photo, plain_photo
from bgdb_sample import UNKNOWN_EAN
from test_bgdb import FakeBgdb
from test_import import use_fake_bgdb

from casa_ludica import scanning


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_a_barcode_is_read_from_a_photo(kind):
    assert scanning.read_barcode(io.BytesIO(barcode_photo(UNKNOWN_EAN, kind=kind))) == UNKNOWN_EAN


def test_large_photos_are_read_too():
    photo = barcode_photo(UNKNOWN_EAN, size=(6000, 4500))
    assert scanning.read_barcode(io.BytesIO(photo)) == UNKNOWN_EAN


def test_a_photo_without_a_barcode_gives_nothing():
    assert scanning.read_barcode(io.BytesIO(plain_photo())) is None


@pytest.mark.parametrize("data", [b"not a picture", b"GIF89a" + b"\0" * 20, b""])
def test_other_files_are_refused(data):
    with pytest.raises(scanning.ScanError):
        scanning.read_barcode(io.BytesIO(data))


def scan(client, data, name="photo.jpg"):
    return client.post(
        "/admin/games/scan",
        files={"photo": (name, data, "image/jpeg")},
        follow_redirects=False,
    )


def test_a_scanned_barcode_is_looked_up(admin, app):
    use_fake_bgdb(app, FakeBgdb())
    response = scan(admin, barcode_photo(UNKNOWN_EAN))
    assert response.headers["location"] == f"/admin/games/find?ean={UNKNOWN_EAN}"
    page = admin.get(response.headers["location"]).text
    assert "BGDB doesn&#39;t know this barcode yet" in page


def test_scanning_problems_are_explained(admin, app):
    use_fake_bgdb(app, FakeBgdb())
    page = scan(admin, plain_photo()).text
    assert "No barcode could be read in the photo" in page
    page = scan(admin, b"not a picture").text
    assert "can&#39;t be opened as a photo" in page


def test_only_admins_can_scan(device):
    response = scan(device(), barcode_photo(UNKNOWN_EAN))
    assert (response.status_code, response.headers["location"]) == (303, "/admin")


def test_huge_pictures_are_refused(monkeypatch):
    from PIL import Image

    data = io.BytesIO()
    Image.new("L", (5100, 5000), 255).save(data, "PNG")  # 25.5 megapixels, a few kilobytes
    with pytest.raises(scanning.ScanError):
        scanning.read_barcode(io.BytesIO(data.getvalue()))
    monkeypatch.setattr(scanning, "MAX_PIXELS", 1000)
    with pytest.raises(scanning.ScanError):
        scanning.read_barcode(io.BytesIO(plain_photo()))


def test_a_missing_photo_goes_back_to_the_page(admin):
    response = admin.post("/admin/games/scan", data={"other": "x"}, follow_redirects=False)
    assert response.headers["location"] == "/admin/games/find"
    assert admin.get("/admin/games/scan", follow_redirects=False).headers["location"] == (
        "/admin/games/find"
    )


def test_uploads_over_25_mb_are_refused(admin):
    response = scan(admin, b"x" * (25 * 1024 * 1024 + 1))
    assert response.status_code == 413
