"""A stand-in for BGG's XML API and picture server, so browser tests never ask the real BGG.

A search finds one made-up game named after the search; its id comes from the name, so tests
that share one database don't find each other's games.
"""

import contextlib
import threading
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from bgg_sample import cover_jpeg, thing

NAMES: dict[int, str] = {}


def made_up_id(word):
    return 800000 + zlib.crc32(word.encode()) % 100000


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - the name http.server calls
        url = urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        here = f"http://{self.headers['host']}"
        kind, body = "application/xml", b'<?xml version="1.0"?><items></items>'
        if self.headers.get("authorization") != "Bearer e2e-bgg-token" and url.path != "/cover.jpg":
            self.send_response(401)
            self.end_headers()
            return
        if url.path == "/xmlapi2/search" and query.get("query", "").isalnum():
            word = query["query"]
            NAMES[made_up_id(word)] = word
            body = (
                '<?xml version="1.0"?><items total="1">'
                f'<item type="boardgame" id="{made_up_id(word)}">'
                f'<name type="primary" value="{word}"/><yearpublished value="2020"/></item></items>'
            ).encode()
        elif url.path == "/xmlapi2/thing" and int(query.get("id", "0")) in NAMES:
            bgg_id = int(query["id"])
            answer = thing(f"{here}/cover.jpg", f"{here}/cover.jpg").replace(
                'id="900001"', f'id="{bgg_id}"', 1
            )
            body = answer.replace('value="Castle Builders"', f'value="{NAMES[bgg_id]}"', 1).encode()
        elif url.path == "/cover.jpg":
            kind, body = "image/jpeg", cover_jpeg()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def serve_fake_bgg():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/xmlapi2"
    finally:
        server.shutdown()
        server.server_close()
