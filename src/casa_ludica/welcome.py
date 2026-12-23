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
    apply_preferences,
    clean_birth_date,
    clean_name,
    name_key,
    save_birth_date,
    start_session,
)
from casa_ludica.web import (
    CurrentProfile,
    Database,
    SmallForm,
    may_add_profile,
    redirect,
    render,
    text,
)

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
    if not isinstance(data, dict) or type(data.get("v")) is not int or data["v"] != 1:
        return None
    return data


def answer_fields(database: sqlite3.Connection, data: dict[str, Any]) -> dict[str, str]:
    """The answers as the fields of the preferences form, so they are saved the same way."""
    features = data.get("f") if isinstance(data.get("f"), dict) else {}
    levels = data.get("l") if isinstance(data.get("l"), dict) else {}
    fields: dict[str, str] = {}
    for trait_id, slug, kind in database.execute("SELECT id, slug, kind FROM traits"):
        if kind == "feature":
            value = features.get(slug)
            # Whole numbers only (type, not isinstance: true and false are ints too)
            # like or no thanks (D105), must have (D130)
            if type(value) is int and value in (2, 1, -1):
                fields[f"trait-{trait_id}"] = str(value)
        elif type(value := levels.get(slug)) is int and value != 0 and -1 <= value <= 5:
            # 1 to 5 (D106); an older link's -1 ("no thanks") becomes 1, very little (D115)
            fields[f"level-{trait_id}"] = str(max(value, 1))
    # Only what the guest answered: saved into a profile, the rest of it stays as it is
    minutes = data.get("m")
    if isinstance(minutes, int) and not isinstance(minutes, bool) and str(minutes) in MINUTES:
        fields["minutes"] = str(minutes)
    # Date of birth (D124); one the app wouldn't take is left out, like other answers
    born = data.get("b")
    if isinstance(born, str):
        try:
            if clean_birth_date(born):
                fields["birth_date"] = born
        except ValueError:
            pass
    return fields


def _save(database: sqlite3.Connection, profile_id: int, fields: dict[str, str]) -> None:
    apply_preferences(database, profile_id, lambda field: fields.get(field, ""))
    if "birth_date" in fields:
        save_birth_date(database, profile_id, fields["birth_date"])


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
    request: Request, database: Database, profile: CurrentProfile, form: SmallForm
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
            _save(database, profile["id"], fields)
        return redirect("/me?saved=1")
    name = clean_name(entered)
    if not name:
        return failed("error_name")
    if not may_add_profile(request, database, name_key(name)):
        return failed("error_too_many_profiles")
    try:
        with database:
            # A guest profile, as when joining a lobby: kept for 30 days unless the guest keeps it
            profile_id = database.execute(
                "INSERT INTO profiles (name, name_key, is_guest) VALUES (?, ?, 1)",
                (name, name_key(name)),
            ).lastrowid
            _save(database, profile_id, fields)
            return start_session(request, database, profile_id, None, "/me?saved=1")
    except sqlite3.IntegrityError:
        return failed("error_name_taken")
