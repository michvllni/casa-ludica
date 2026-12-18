"""A stand-in for GameUPC's production API, so browser tests never ask the real GameUPC.

Barcodes from the in-store range (starting with 2) get one suggestion named after the barcode,
which the fake BGDB then finds by that name; other barcodes get none, so BGDB is asked instead.
"""

import contextlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "e2e-gameupc-key"
VOTES: list[tuple[str, int, str]] = []


def suggested_name(ean):
    return f"Upc{ean}"


def suggested_id(ean):
    return 900000 + int(ean[-6:])


class _Handler(BaseHTTPRequestHandler):
    def _parts(self):
        if self.headers.get("x-api-key") != KEY:
            self._send(403, {"message": "Forbidden"})
            return None
        parts = self.path.split("?")[0].strip("/").split("/")
        return parts if parts[:2] == ["v1", "upc"] and len(parts) >= 3 else None

    def do_GET(self):  # noqa: N802 - the name http.server calls
        parts = self._parts()
        if parts is None:
            return
        ean = parts[2]
        if ean.startswith("2"):
            body = {
                "upc": ean,
                "bgg_info_status": "choose_from_bgg_info_or_search",
                "bgg_info": [
                    {
                        "id": suggested_id(ean),
                        "name": suggested_name(ean),
                        "published": "2021",
                        "confidence": 80,
                    }
                ],
            }
        else:
            body = {"upc": ean, "bgg_info_status": "choose_from_bgg_info_or_search", "bgg_info": []}
        self._send(200, body)

    def do_POST(self):  # noqa: N802
        parts = self._parts()
        if parts is None:
            return
        length = int(self.headers.get("content-length") or 0)
        user = json.loads(self.rfile.read(length) or b"{}").get("user_id", "")
        VOTES.append((parts[2], int(parts[4]), user))
        self._send(200, {"status": "ok"})

    def _send(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def serve_fake_gameupc():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/v1"
    finally:
        server.shutdown()
        server.server_close()
