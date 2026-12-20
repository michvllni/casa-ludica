"""Made-up BGDB answers in BGDB's format, for tests. No test talks to the real BGDB."""

import json

CASTLE_ID = "11111111-2222-4333-8444-555555555555"
TOWER_ID = "66666666-7777-4888-9999-000000000000"
EAN = "4006000000008"  # a made-up EAN-13 with a correct check digit
UNKNOWN_EAN = "4006000000015"


def summary(game):
    keys = ("id", "slug", "name", "originalName", "kind", "yearPublished", "players")
    return {key: game[key] for key in keys}


CASTLE = {
    "id": CASTLE_ID,
    "slug": "castle-builders",
    "name": "Burgbauer – Jubiläumsausgabe",
    "originalName": "Castle Builders",
    "kind": "game",
    "yearPublished": 2001,
    "players": {"min": 2, "max": 5},
    "playtime": {"min": 45, "max": 90},
    "minAge": 10,
    "translated": True,
    # BGDB hides runs of variation selectors after first words; the import drops them (D116)
    "description": "Baut\ufe0d\ufe02\ufe0d\ufe04\ufe0f\ufe08\ufe0e\ufe09 gemeinsam eine Burg.",
    "original": {"description": "Build a castle together."},
    "names": [
        {"name": "Burgbauer – Jubiläumsausgabe", "language": "de", "primary": True},
        {"name": "Burgbauer", "language": "de", "primary": False},
        {"name": "Castle Builders", "language": "de", "primary": False},
        {"name": "Castle Builders", "language": "en", "primary": True},
    ],
    "complexity": {"average": 2.2, "votes": 20},
    "credits": {
        "mechanics": [
            {"slug": "dice-rolling", "name": "Dice Rolling"},
            {"slug": "x", "name": "Castle Stacking"},
        ],
        "categories": [{"slug": "medieval", "name": "Medieval"}],
    },
    "relations": {"expansionOf": []},
}

TOWER = {
    **CASTLE,
    "id": TOWER_ID,
    "slug": "castle-builders-tower",
    "name": "Burgbauer: Der Turm",
    "originalName": "Castle Builders: The Tower",
    "kind": "expansion",
    "translated": False,
    "description": "Adds a tower.",
    "original": None,
    "names": [{"name": "Burgbauer: Der Turm", "language": "de", "primary": True}],
    "complexity": {"average": 2.4, "votes": 1},
    "credits": {"mechanics": [], "categories": []},
    "relations": {"expansionOf": [{"id": CASTLE_ID, "slug": "castle-builders"}]},
}

GAMES = {CASTLE_ID: CASTLE, "castle-builders": CASTLE, TOWER_ID: TOWER}


def answer(path, query):
    """(status, JSON body) for an API path such as /search and its query parameters."""
    if path == "/search":
        text = query.get("q", "").casefold()
        hits = [summary(g) for g in (CASTLE, TOWER) if text and text in json.dumps(g).casefold()]
        return 200, {"query": text, "total": len(hits), "data": hits}
    if path == "/editions":
        if query.get("ean") == EAN:
            return 200, {
                "ean": EAN,
                "data": [{"edition": {"language": "de"}, "game": summary(CASTLE)}],
            }
        return 404, {"code": "barcode_not_found", "error": "No edition has this barcode yet."}
    if path.startswith("/games/") and path.removeprefix("/games/") in GAMES:
        return 200, {"data": GAMES[path.removeprefix("/games/")]}
    return 404, {"code": "not_found", "error": "No game has this id."}
