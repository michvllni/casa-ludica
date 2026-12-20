"""Turns a BGDB game into the values of the game form, for the admin to check before saving."""

import sqlite3
from dataclasses import dataclass, field
from typing import Any

from casa_ludica import games
from casa_ludica.hidden_text import strip_hidden

# Games are imported with their German names and texts; English goes into the second description
LANGUAGE = "de"
MAX_DESCRIPTION = 5000
MIN_COMPLEXITY_VOTES = 3


@dataclass
class Imported:
    values: dict[str, str]
    strengths: dict[int, float] = field(default_factory=dict)
    chosen_tags: set[int] = field(default_factory=set)
    new_tags: list[str] = field(default_factory=list)
    category_tags: list[str] = field(default_factory=list)
    title_choices: list[str] = field(default_factory=list)


def _number(value: Any, lowest: int, highest: int) -> str:
    if isinstance(value, int) and not isinstance(value, bool) and lowest <= value <= highest:
        return str(value)
    return ""


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _text(value: Any) -> str:
    return strip_hidden(value) if isinstance(value, str) else ""  # D116


def _usable_name(name: Any) -> bool:
    return isinstance(name, str) and bool(name.strip()) and name.isprintable()


def _usable_tag(name: Any) -> bool:
    return isinstance(name, str) and 1 <= len(name) <= 60 and name.isprintable()


# BGDB names some tags differently from BGG, cuts some off, or doubles them in lower case. These
# arrive as the BGG tag they mean, with BGG's kind for it, or not at all (None) (D93)
TAG_ALIASES: dict[str, tuple[str, str] | None] = {
    "adventure board game": ("Adventure", "category"),
    "board wargame": ("Wargame", "category"),
    "cooperative board game": ("Cooperative Game", "mechanic"),
    "deduction game": ("Deduction", "category"),
    "dexterity": ("Action / Dexterity", "category"),
    "dice": ("Dice Rolling", "mechanic"),
    "dice game": ("Dice Rolling", "mechanic"),
    "investigation game": ("Deduction", "category"),
    "mystery / cri": ("Murder/Mystery", "category"),
    "party": ("Party Game", "category"),
    "polic": None,
    "resource management mechanic": None,
    "roll-and-move game": ("Roll / Spin and Move", "mechanic"),
    "tile-based game": ("Tile Placement", "mechanic"),
}


def _tag_name(name: str, kind: str) -> tuple[str, str] | None:
    """The tag's name and kind ("mechanic" or "category") as BGG has them, or None to skip it."""
    name = " ".join(name.split())
    return TAG_ALIASES.get(name.casefold(), (name, kind))


def from_bgdb(database: sqlite3.Connection, game: dict[str, Any]) -> Imported:
    entries = [_dict(n) for n in _list(game.get("names"))]
    names = [n["name"] for n in entries if _usable_name(n.get("name"))]
    local = [n["name"] for n in entries if n.get("language") == LANGUAGE and n.get("name") in names]
    # The plain name ("Catan") beats the name of one edition ("Catan – Jubiläumsausgabe");
    # names with characters that can't be shown are left out, like in the list of choices
    original, name = game.get("originalName"), game.get("name")
    if original in local:
        title = original
    elif _usable_name(name):
        title = name
    else:
        title = (local or names or [""])[0]
    # No hidden characters in the titles offered (D116)
    title = " ".join(strip_hidden(title).split())
    cleaned = (" ".join(strip_hidden(name).split()) for name in [title, *local, *names])
    choices = list(dict.fromkeys(name for name in cleaned if name and len(name) <= 120))

    players = _dict(game.get("players"))
    playtime = _dict(game.get("playtime"))
    min_minutes = playtime.get("min") or playtime.get("max")
    max_minutes = playtime.get("max") or playtime.get("min")
    # Texts are kept exactly as BGDB sends them (D72)
    if game.get("translated") is True:
        description_de = game.get("description") or ""
        description_en = _dict(game.get("original")).get("description") or ""
    else:
        description_de, description_en = "", game.get("description") or ""

    values = {
        "title": title[:120],
        "min_players": _number(players.get("min"), 1, 99),
        "max_players": _number(players.get("max"), 1, 99),
        "min_minutes": _number(min_minutes, 1, 1440),
        "max_minutes": _number(max_minutes, 1, 1440),
        "min_age": _number(game.get("minAge"), 0, 99),
        "description_de": _text(description_de)[:MAX_DESCRIPTION],
        "description_en": _text(description_en)[:MAX_DESCRIPTION],
        "base_game_id": _base_game(database, game),
        "bgdb_id": str(game.get("id") or ""),
        "bgdb_slug": str(game.get("slug") or ""),
    }
    imported = Imported(values=values, title_choices=choices[:15])

    # Tags 1:1 from BGDB's mechanics and categories, which use BGG's names
    known = {tag["name"].casefold(): tag["id"] for tag in games.all_tags(database)}
    credits = _dict(game.get("credits"))
    for section, sent_kind in (("mechanics", "mechanic"), ("categories", "category")):
        for entry in _list(credits.get(section)):
            name = _dict(entry).get("name")
            if not _usable_tag(name):
                continue
            tag = _tag_name(name, sent_kind)
            if tag is None:
                continue
            name, kind = tag
            if name.casefold() in known:
                imported.chosen_tags.add(known[name.casefold()])
            elif name not in imported.new_tags and len(imported.new_tags) < 20:
                imported.new_tags.append(name)
                if kind == "category":
                    imported.category_tags.append(name)

    complexity = _dict(game.get("complexity"))
    average, votes = complexity.get("average"), complexity.get("votes")
    trait = database.execute(
        "SELECT id FROM traits WHERE slug = 'complexity' AND kind = 'level'"
    ).fetchone()
    if (
        trait
        and isinstance(average, int | float)
        and 0 <= average <= 5  # also refuses NaN and huge numbers
        and isinstance(votes, int)
        and votes >= MIN_COMPLEXITY_VOTES
    ):
        imported.strengths[trait["id"]] = min(5.0, max(0.0, round(average * 2) / 2))
    return imported


def _base_game(database: sqlite3.Connection, game: dict[str, Any]) -> str:
    """The game in the collection this one expands, if it is there."""
    if game.get("kind") != "expansion":
        return ""
    for base in _list(_dict(game.get("relations")).get("expansionOf")):
        base_id = _dict(base).get("id")
        if not isinstance(base_id, str):
            continue
        row = database.execute(
            "SELECT id FROM games WHERE bgdb_id = ? AND base_game_id IS NULL ORDER BY id",
            (base_id,),
        ).fetchone()
        if row:
            return str(row["id"])
    return ""


def collection_ids(database: sqlite3.Connection) -> dict[str, int]:
    """BGDB id → game id, for games already in the collection."""
    rows = database.execute("SELECT id, bgdb_id FROM games WHERE bgdb_id IS NOT NULL")
    return {row["bgdb_id"]: row["id"] for row in rows}


def game_with_barcode(database: sqlite3.Connection, ean: str) -> sqlite3.Row | None:
    return database.execute(
        "SELECT games.* FROM barcodes JOIN games ON games.id = barcodes.game_id"
        " WHERE barcodes.ean = ?",
        (ean,),
    ).fetchone()
