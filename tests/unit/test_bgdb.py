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


class Raw:
    """Answers every request with the same raw body."""

    def __init__(self, body):
        self.body = body
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        return Response(self.body, headers())


@pytest.mark.parametrize(
    "body",
    [
        b"x" * (bgdb.MAX_ANSWER + 1),
        b"[1, 2]",
        b"not json",
        b'{"data": NaN}',
        b'{"data": [1, 2]}',
        b'{"data": "a game"}',
    ],
)
def test_odd_answers_count_as_unavailable(body):
    with pytest.raises(bgdb.BgdbError) as caught:
        client(Raw(body)).game(CASTLE_ID, "de")
    assert caught.value.kind == "unavailable"


@pytest.mark.parametrize(
    "body",
    [
        b'{"data": "x"}',
        b'{"data": [1, {"game": 2}, {"id": "", "name": "x"}, {"game": {"players": 3}}]}',
        b'{"data": [{"id": "a/b", "name": "x"}, {"id": "ok", "name": " "}]}',
        b"{}",
    ],
)
def test_odd_lists_give_nothing_to_show(body):
    found = client(Raw(body))
    assert found.search("castle", "de") == []
    assert found.barcode(EAN) == []


def test_after_a_limit_nothing_is_asked_until_the_wait_is_over():
    fake = FakeBgdb(status=429, retry_after=600)
    now = [0.0]
    source = client(fake, clock=lambda: now[0])
    with pytest.raises(bgdb.BgdbError):
        source.search("castle", "de")
    now[0] = 300
    with pytest.raises(bgdb.BgdbError) as caught:
        source.search("other", "de")
    assert (caught.value.kind, caught.value.wait_seconds) == ("limit", 301)
    assert len(fake.requests) == 1
    now[0] = 601
    fake.status = None
    assert source.search("castle", "de")


def test_unknown_barcodes_are_kept_for_a_while():
    fake = FakeBgdb()
    source = client(fake)
    source.barcode(UNKNOWN_EAN)
    source.barcode(UNKNOWN_EAN)
    assert len(fake.requests) == 1


def test_answers_in_different_languages_are_kept_apart():
    fake = FakeBgdb()
    source = client(fake)
    source.game(CASTLE_ID, "de")
    source.game(CASTLE_ID, "en")
    assert len(fake.requests) == 2


def test_the_memory_has_a_limit(monkeypatch):
    monkeypatch.setattr(bgdb, "MAX_KEPT", 3)
    fake = FakeBgdb()
    source = client(fake)
    for word in ("a", "b", "c", "d"):
        source.search(word, "de")
    assert len(source._cache) == 3


def test_redirects_are_not_followed():
    """A redirect could carry the token to another host, so it is refused."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            seen.append((self.path, self.headers.get("Authorization")))
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        source = bgdb.Client(f"http://127.0.0.1:{server.server_address[1]}/v1", token="bgdb_x")
        with pytest.raises(bgdb.BgdbError) as caught:
            source.search("castle", "de")
    finally:
        server.shutdown()
        server.server_close()
    assert caught.value.kind == "unavailable"
    assert [path for path, _ in seen] == ["/v1/search?q=castle&lang=de&limit=20"]
