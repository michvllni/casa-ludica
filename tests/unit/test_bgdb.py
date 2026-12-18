import io
import json
import urllib.error
import urllib.parse
from email.message import Message

import pytest
from bgdb_sample import CASTLE_ID, EAN, UNKNOWN_EAN, answer

from casa_ludica import bgdb


def headers(**values):
    message = Message()
    for key, value in values.items():
        message[key.replace("_", "-")] = str(value)
    return message


class Response(io.BytesIO):
    def __init__(self, body, header):
        super().__init__(body)
        self.headers = header


class FakeBgdb:
    """Answers like BGDB from the sample data; remembers what was asked."""

    def __init__(self, status=None, retry_after=None):
        self.requests = []
        self.status = status
        self.retry_after = retry_after

    def __call__(self, request, timeout):
        self.requests.append(request)
        url = urllib.parse.urlsplit(request.full_url)
        path = url.path.removeprefix("/v1")
        status, body = answer(path, dict(urllib.parse.parse_qsl(url.query)))
        status = self.status or status
        header = headers(x_ratelimit_weekly_detail_remaining=47, x_ratelimit_weekly_detail_limit=50)
        if self.retry_after:
            header["retry-after"] = str(self.retry_after)
        data = json.dumps(body).encode()
        if status != 200:
            raise urllib.error.HTTPError(request.full_url, status, "", header, io.BytesIO(data))
        return Response(data, header)


def client(fake, **settings):
    return bgdb.Client("https://bgdb.test/v1", opener=fake, **settings)


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        (EAN, EAN),
        ("400-6000 000008", EAN),
        ("036000291452", "0036000291452"),  # a UPC-A
        ("4006000000009", None),  # wrong check digit
        ("40060000000", None),
        ("abc", None),
        ("", None),
    ],
)
def test_barcodes_are_checked(typed, expected):
    assert bgdb.valid_ean(typed) == expected


def test_search_finds_games():
    hits = client(FakeBgdb()).search("castle", "de")
    assert [hit.id for hit in hits][0] == CASTLE_ID
    assert hits[0].name == "Burgbauer – Jubiläumsausgabe"
    assert (hits[0].min_players, hits[0].max_players, hits[0].year) == (2, 5, 2001)
    assert hits[1].expansion


def test_answers_are_kept_for_a_while():
    fake = FakeBgdb()
    now = [0.0]
    source = client(fake, clock=lambda: now[0])
    source.game(CASTLE_ID, "de")
    source.game(CASTLE_ID, "de")
    assert len(fake.requests) == 1
    now[0] = bgdb.GAME_SECONDS + 1
    source.game(CASTLE_ID, "de")
    assert len(fake.requests) == 2


def test_the_token_is_sent_and_lookups_left_are_noted():
    fake = FakeBgdb()
    source = client(fake, token="bgdb_secret")
    source.game(CASTLE_ID, "de")
    assert fake.requests[0].get_header("Authorization") == "Bearer bgdb_secret"
    assert "casa-ludica" in fake.requests[0].get_header("User-agent")
    assert (source.lookups_left, source.lookups_limit) == (47, 50)


def test_no_token_sends_no_authorization():
    fake = FakeBgdb()
    client(fake).search("castle", "de")
    assert not fake.requests[0].has_header("Authorization")


def test_unknown_barcodes_give_no_games():
    assert [hit.id for hit in client(FakeBgdb()).barcode(EAN)] == [CASTLE_ID]
    assert client(FakeBgdb()).barcode(UNKNOWN_EAN) == []


def test_a_limit_says_how_long_to_wait():
    with pytest.raises(bgdb.BgdbError) as caught:
        client(FakeBgdb(status=429, retry_after=3600)).search("castle", "de")
    assert (caught.value.kind, caught.value.wait_seconds) == ("limit", 3600)


@pytest.mark.parametrize(("status", "kind"), [(500, "unavailable"), (404, "not_found")])
def test_errors_are_named(status, kind):
    with pytest.raises(bgdb.BgdbError) as caught:
        client(FakeBgdb(status=status)).game(CASTLE_ID, "de")
    assert caught.value.kind == kind


def test_no_network_counts_as_unavailable():
    def offline(request, timeout):
        raise urllib.error.URLError("no route")

    with pytest.raises(bgdb.BgdbError) as caught:
        client(offline).search("castle", "de")
    assert caught.value.kind == "unavailable"


def test_odd_game_ids_are_never_sent():
    fake = FakeBgdb()
    with pytest.raises(bgdb.BgdbError):
        client(fake).game("../account", "de")
    assert fake.requests == []


def test_the_token_can_come_from_a_file(tmp_path, monkeypatch):
    secret = tmp_path / "token"
    secret.write_text("bgdb_from_file\n")
    monkeypatch.setenv("CASA_LUDICA_BGDB_TOKEN_FILE", str(secret))
    assert bgdb.configured_token() == "bgdb_from_file"
    secret.write_text("\n")
    with pytest.raises(ValueError, match="empty"):
        bgdb.configured_token()
