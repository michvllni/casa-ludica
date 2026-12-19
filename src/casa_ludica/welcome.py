"""Profiles prepared before a visit (D104).

The guest page on GitHub Pages has no server: it puts a guest's answers into a link to
/welcome, after the "#", so they reach this app only when the guest opens the link here and
saves them. The answers name traits by slug, since the page knows no database ids.
"""

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Request, Response

from casa_ludica.profiles import (
    MAX_MINUTES,
    MINUTES,
    NO_THANKS_STOP,
    SCORE,
    apply_preferences,
    clean_name,
    name_key,
    start_session,
)
from casa_ludica.web import CurrentProfile, Database, Form, redirect, render, text

router = APIRouter()
MAX_ANSWERS = 5000  # characters; a full set of answers is well below 1000


def read_answers(raw: str) -> dict[str, Any] | None:
    """The answers as the guest page writes them, or None if they aren't."""
    if not raw or len(raw) > MAX_ANSWERS:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("v") != 1:
        return None
    return data


def _plain(value: object) -> bool:
    """A JSON number that isn't true or false."""
    return isinstance(value, int | float) and not isinstance(value, bool)


def _number(value: object) -> str:
    """A slider value as the form sends it, or "" when it isn't one."""
    if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= 5:
        return ""  # also before float(): a huge whole number would not fit
    written = str(float(value))
    return written if SCORE.fullmatch(written) else ""


def answer_fields(database: sqlite3.Connection, data: dict[str, Any]) -> dict[str, str]:
    """The answers as the fields of the preferences form, so they are saved the same way."""
    features = data.get("f") if isinstance(data.get("f"), dict) else {}
    levels = data.get("l") if isinstance(data.get("l"), dict) else {}
    fields: dict[str, str] = {}
    for trait_id, slug, kind in database.execute("SELECT id, slug, kind FROM traits"):
        if kind == "feature":
            value = features.get(slug)
            if type(value) is int and value in (1, -1):  # like or no thanks (D105)
                fields[f"trait-{trait_id}"] = str(value)
        elif _plain(value := levels.get(slug)) and value == -1:
            fields[f"level-{trait_id}"] = NO_THANKS_STOP
        elif (level := _number(value)) and float(level) > 0:
            fields[f"level-{trait_id}"] = level
    # Only what the guest answered: saved into a profile, the rest of it stays as it is
    minutes = data.get("m")
    if isinstance(minutes, int) and not isinstance(minutes, bool) and str(minutes) in MINUTES:
        fields["minutes"] = str(minutes)
    return fields


def _names(database: sqlite3.Connection, language: str) -> dict[str, dict[str, str]]:
    """Trait names by slug, so the page can show the answers before they are saved."""
    names: dict[str, dict[str, str]] = {"feature": {}, "level": {}}
    for row in database.execute("SELECT slug, kind, name_de, name_en FROM traits"):
        names[row["kind"]][row["slug"]] = row[f"name_{language}"]
    return names


def _page(
    request: Request,
    database: Database,
    profile: sqlite3.Row | None,
    status: int = 200,
    **context: object,
) -> Response:
    # Names in both languages: the page's script picks the page's own
    names = {language: _names(database, language) for language in ("de", "en")}
    return render(
        request,
        "welcome.html",
        status=status,
        profile=profile,
        names=names,
        max_minutes=MAX_MINUTES,
        **{"answers": "", "name": "", **context},
    )


@router.get("/welcome")
def welcome(request: Request, database: Database, profile: CurrentProfile) -> Response:
    return _page(request, database, profile)


@router.post("/welcome")
def take_answers(
    request: Request, database: Database, profile: CurrentProfile, form: Form
) -> Response:
    raw = text(form, "answers")
    data = read_answers(raw)
    entered = text(form, "name")

    def failed(error: str) -> Response:
        return _page(request, database, profile, status=422, error=error, answers=raw, name=entered)

    if data is None:
        # Not sent back: it would only fail again
        return _page(request, database, profile, status=422, error="welcome_broken", name=entered)
    fields = answer_fields(database, data)
    if text(form, "into") == "mine" and profile:
        with database:
            apply_preferences(database, profile["id"], lambda field: fields.get(field, ""))
        return redirect("/me?saved=1")
    name = clean_name(entered)
    if not name:
        return failed("error_name")
    try:
        with database:
            # A guest profile, as when joining a lobby: kept for 30 days unless the guest keeps it
            profile_id = database.execute(
                "INSERT INTO profiles (name, name_key, is_guest) VALUES (?, ?, 1)",
                (name, name_key(name)),
            ).lastrowid
            apply_preferences(database, profile_id, lambda field: fields.get(field, ""))
            return start_session(request, database, profile_id, None, "/me?saved=1")
    except sqlite3.IntegrityError:
        return failed("error_name_taken")
