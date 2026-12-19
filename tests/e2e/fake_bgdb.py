"""A stand-in for the BGDB API, so browser tests never spend real lookups.

Every title search finds one made-up game named after the search, so tests that share one
database don't find each other's games.
"""

import contextlib
import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def made_up_game(word):
    return {
        "id": f"e2e-{word}",
        "slug": f"e2e-{word}",
        "name": f"{word} – Sonderausgabe",
        "originalName": word,
        "kind": "game",
        "yearPublished": 2020,
        "players": {"min": 2, "max": 4},
        "playtime": {"min": 30, "max": 60},
        "minAge": 8,
        "translated": True,
        "description": "Ein erfundenes Spiel für Tests.",
        "original": {"description": "A made-up game for tests."},
        "names": [
            {"name": f"{word} – Sonderausgabe", "language": "de", "primary": True},
            {"name": word, "language": "de", "primary": False},
        ],
        "complexity": {"average": 3.1, "votes": 12},
        "credits": {
            "mechanics": [{"slug": "dice-rolling", "name": "Dice Rolling"}],
            "categories": [{"slug": "fantasy", "name": "Fantasy"}],
        },
        "relations": {"expansionOf": []},
    }


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - the name http.server calls
        url = urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        path = url.path.removeprefix("/v1")
        status, body = 404, {"code": "not_found"}
        if path == "/search" and query.get("q", "").isalnum():
            if query["q"].startswith("Slow"):  # a search that takes a while, to watch the page wait
                time.sleep(2)
            game = made_up_game(query["q"])
            status, body = 200, {"total": 1, "data": [game]}
        elif path.startswith("/games/e2e-"):
            word = path.removeprefix("/games/e2e-")
            status, body = 200, {"data": made_up_game(word)}
        elif path == "/editions":
            status, body = 404, {"code": "barcode_not_found"}
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("x-ratelimit-weekly-detail-limit", "250")
        self.send_header("x-ratelimit-weekly-detail-remaining", "249")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def serve_fake_bgdb():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/v1"
    finally:
        server.shutdown()
        server.server_close()
