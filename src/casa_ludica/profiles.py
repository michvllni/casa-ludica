"""Profiles: create, enter, leave, preferences and PIN."""

import re
import sqlite3
import unicodedata
from collections.abc import Callable
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Request, Response

from casa_ludica import loans
from casa_ludica.ranking import NO_LENGTH_LIMIT
from casa_ludica.security import hash_secret, hash_token, new_token, verify_secret
from casa_ludica.web import (
    SESSION_COOKIE,
    CurrentProfile,
    Database,
    Form,
    may_add_profile,
    redirect,
    render,
    set_cookie,
    text,
)

router = APIRouter()

MAX_MINUTES = NO_LENGTH_LIMIT  # the slider's end, meaning this long or longer
MINUTES = {str(value): value for value in range(15, MAX_MINUTES + 1, 15)}
EARLIEST_BIRTH = date(1900, 1, 1)
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)


def clean_birth_date(value: str) -> str | None:
    """A date of birth as stored (D124): None for an empty field, else the ISO date. Raises
    ValueError for anything but a real date from 1900 to today."""
    if not value:
        return None
    if not ISO_DATE.fullmatch(value):
        raise ValueError(value)
    born = date.fromisoformat(value)
    if not EARLIEST_BIRTH <= born <= date.today():
        raise ValueError(value)
    return born.isoformat()


def save_birth_date(database: sqlite3.Connection, profile_id: int, value: str | None) -> None:
    database.execute("UPDATE profiles SET birth_date = ? WHERE id = ?", (value, profile_id))


EMOJI_JOINER = re.compile(r"(?<=[^\w\s])\u200d(?=[^\w\s])")
BLANK_LETTERS = re.compile("[\u115f\u1160\u3164\uffa0]")  # letters that show nothing

ProfileId = Annotated[int, Path(ge=1, lt=2**63)]  # what SQLite can store


def _valid_pin(pin: str) -> bool:
    return re.fullmatch(r"[0-9]{4,8}", pin) is not None


def clean_name(name: str) -> str | None:
    """The name in a uniform spelling, or None if it can't be used."""
    name = unicodedata.normalize("NFC", " ".join(name.split()))
    # No control or invisible characters, except the joiner between emoji such as families
    visible = EMOJI_JOINER.sub("", name)
    usable = visible and visible.isprintable() and not BLANK_LETTERS.search(visible)
    return name if usable and len(name) <= 30 else None


def name_key(name: str) -> str:
    return unicodedata.normalize("NFC", name.casefold())


def start_session(
    request: Request,
    database: sqlite3.Connection,
    profile_id: int,
    pin_hash: str | None,
    target: str,
) -> Response:
    """Let this device use the profile. The caller commits.

    pin_hash is the one that was checked. If it was changed in the meantime, the device stays out.
    """
    token = new_token()
    started = database.execute(
        "INSERT INTO sessions (token_hash, profile_id)"
        " SELECT ?, id FROM profiles WHERE id = ? AND pin_hash IS ?",
        (hash_token(token), profile_id, pin_hash),
    ).rowcount
    if not started:
        return redirect("/")
    _end_session(request, database)
    response = redirect(target)
    set_cookie(request, response, SESSION_COOKIE, token)
    return response


def _end_session(request: Request, database: sqlite3.Connection) -> None:
    if token := request.cookies.get(SESSION_COOKIE):
        database.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))


GUEST_DAYS = 30
LOBBY_ADDRESS = re.compile(r"/lobbies/[A-Z]{4}")


def old_guests(database: sqlite3.Connection) -> list[int]:
    """Guests made more than 30 days ago who didn't keep their profile (D14), unless they
    still have a game of ours (D102)."""
    return [
        row[0]
        for row in database.execute(
            "SELECT id FROM profiles WHERE is_guest = 1 AND created_at < datetime('now', ?)"
            " AND id NOT IN (SELECT profile_id FROM loans WHERE returned_on IS NULL)",
            (f"-{GUEST_DAYS} days",),
        )
    ]


def next_address(value: str) -> str:
    """Where to go after choosing a profile: a lobby, or else the start page."""
    return value if LOBBY_ADDRESS.fullmatch(value) else "/"


@router.get("/")
def home(request: Request, database: Database, profile: CurrentProfile) -> Response:
    after = next_address(request.query_params.get("next", ""))
    if profile:
        return redirect(after) if after != "/" else render(request, "home.html", profile=profile)
    profiles = database.execute("SELECT * FROM profiles ORDER BY is_guest, name_key").fetchall()
    return render(request, "choose_profile.html", profiles=profiles, after=after)


@router.get("/profiles")
def reopened_form() -> Response:
    return redirect("/profiles/new")


@router.get("/profiles/new")
def new_profile(request: Request) -> Response:
    return render(request, "new_profile.html", name="", pin_again=False)


@router.post("/profiles")
def create_profile(request: Request, database: Database, form: Form) -> Response:
    entered = text(form, "name")
    name = clean_name(entered)
    pin = text(form, "pin")

    def failed(error: str) -> Response:
        # The PIN is never sent back, so say that it has to be entered again
        return render(
            request,
            "new_profile.html",
            status=422,
            name=name or entered,
            error=error,
            pin_again=bool(pin),
        )

    if not name:
        return failed("error_name")
    if pin and not _valid_pin(pin):
        return failed("error_pin_format")
    if not may_add_profile(request, database, name_key(name)):
        return failed("error_too_many_profiles")
    pin_hash = hash_secret(pin) if pin else None
    try:
        with database:
            profile_id = database.execute(
                "INSERT INTO profiles (name, name_key, pin_hash) VALUES (?, ?, ?)",
                (name, name_key(name), pin_hash),
            ).lastrowid
            return start_session(request, database, profile_id, pin_hash, "/me")
    except sqlite3.IntegrityError:
        return failed("error_name_taken")


@router.get("/profiles/{profile_id}/enter")
def enter_pin(request: Request, database: Database, profile_id: ProfileId) -> Response:
    target = database.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    if not target or not target["pin_hash"]:
        return redirect("/")
    after = next_address(request.query_params.get("next", ""))
    return render(request, "enter_pin.html", target=target, after=after)


@router.post("/profiles/{profile_id}/enter")
def enter_profile(
    request: Request, database: Database, form: Form, profile_id: ProfileId
) -> Response:
    target = database.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    if not target:
        return redirect("/")
    if target["pin_hash"]:
        limiter = request.app.state.pin_limiter
        if not limiter.try_acquire(profile_id):
            return render(
                request,
                "enter_pin.html",
                status=429,
                target=target,
                error="error_too_many",
                after=next_address(text(form, "next")),
            )
        if not verify_secret(text(form, "pin"), target["pin_hash"]):
            return render(
                request,
                "enter_pin.html",
                status=403,
                target=target,
                error="error_pin_wrong",
                after=next_address(text(form, "next")),
            )
        limiter.reset(profile_id)
    with database:
        return start_session(
            request, database, profile_id, target["pin_hash"], next_address(text(form, "next"))
        )


@router.post("/leave")
def leave_profile(request: Request, database: Database) -> Response:
    with database:
        _end_session(request, database)
    response = redirect("/")
    response.delete_cookie(SESSION_COOKIE)
    return response


def answers(
    database: sqlite3.Connection, profile_id: int
) -> tuple[list[sqlite3.Row], list[sqlite3.Row]]:
    """Every feature with the profile's choice (0 for don't care) and every level with the
    level wanted (None for don't care), in the order of the Me page."""
    traits = database.execute(
        "SELECT traits.*, coalesce(choice, 0) AS choice"
        " FROM traits LEFT JOIN preferences ON trait_id = traits.id AND profile_id = ?"
        " WHERE kind = 'feature' ORDER BY position, traits.id",
        (profile_id,),
    ).fetchall()
    levels = database.execute(
        "SELECT traits.*, level FROM traits"
        " LEFT JOIN level_preferences ON trait_id = traits.id AND profile_id = ?"
        " WHERE kind = 'level' ORDER BY position, traits.id",
        (profile_id,),
    ).fetchall()
    return traits, levels


@router.get("/me")
def me(
    request: Request,
    database: Database,
    profile: CurrentProfile,
    saved: str = "",
    kept: str = "",
    error: str = "",
) -> Response:
    if not profile:
        return redirect("/")
    traits, levels = answers(database, profile["id"])
    return render(
        request,
        "me.html",
        profile=profile,
        traits=traits,
        levels=levels,
        max_minutes=MAX_MINUTES,
        saved=bool(saved),
        kept=bool(kept),
        guest_days=GUEST_DAYS,
        borrowed=loans.borrowed_by(database, profile["id"]),
        today=date.today().isoformat(),
        error="error_birth_date" if error == "birth_date" else None,
    )


@router.post("/me")
def save_preferences(
    request: Request, database: Database, profile: CurrentProfile, form: Form
) -> Response:
    if not profile:
        return redirect("/")
    try:
        birth_date, wrong = clean_birth_date(text(form, "birth_date")), False
    except ValueError:
        # Only a browser without a date picker lets this through: the rest is saved
        birth_date, wrong = None, True
    with database:
        apply_preferences(database, profile["id"], lambda field: text(form, field))
        if "birth_date" in form and not wrong:  # the Me page always sends it, empty removes it
            save_birth_date(database, profile["id"], birth_date)
    return redirect("/me?error=birth_date" if wrong else "/me?saved=1")


# must have (D130), like, don't care, no thanks (D105)
FEATURE_CHOICES = {"2": 2, "1": 1, "0": 0, "-1": -1}
LEVELS = {"0", "1", "2", "3", "4", "5"}  # don't care, the level wanted (D106, D115)


def apply_preferences(
    database: sqlite3.Connection, profile_id: int, field: Callable[[str], str]
) -> None:
    """Saves the answers of the preferences form; field gives a form field's value ("" if
    missing). Traits the answers don't mention stay as they are."""
    traits = database.execute("SELECT id, kind FROM traits").fetchall()
    for trait_id, kind in traits:
        if kind == "level":
            _save_level(database, profile_id, trait_id, field)
            continue
        choice = FEATURE_CHOICES.get(field(f"trait-{trait_id}"))
        if choice is None:
            continue  # not part of this form, for example a trait added in the meantime
        if choice == 0:  # don't care: no row (D105)
            database.execute(
                "DELETE FROM preferences WHERE profile_id = ? AND trait_id = ?",
                (profile_id, trait_id),
            )
            continue
        database.execute(
            "INSERT INTO preferences (profile_id, trait_id, choice) VALUES (?, ?, ?)"
            " ON CONFLICT (profile_id, trait_id) DO UPDATE SET choice = excluded.choice",
            (profile_id, trait_id, choice),
        )
    if field("minutes"):  # the Me page always sends it, "0" for any length
        database.execute(
            "UPDATE profiles SET preferred_minutes = ? WHERE id = ?",
            (MINUTES.get(field("minutes")), profile_id),
        )


def _save_level(
    database: sqlite3.Connection, profile_id: int, trait_id: int, field: Callable[[str], str]
) -> None:
    # One slider in whole steps (D106, D115): 0 don't care, 1 to 5 the level wanted
    level = field(f"level-{trait_id}")
    if level not in LEVELS:
        return  # not part of this form
    if level == "0":
        database.execute(
            "DELETE FROM level_preferences WHERE profile_id = ? AND trait_id = ?",
            (profile_id, trait_id),
        )
        return
    database.execute(
        "INSERT INTO level_preferences (profile_id, trait_id, level) VALUES (?, ?, ?)"
        " ON CONFLICT (profile_id, trait_id) DO UPDATE SET level = excluded.level",
        (profile_id, trait_id, int(level)),
    )


@router.get("/me/pin")
def pin_page(request: Request, profile: CurrentProfile, saved: str = "") -> Response:
    if not profile:
        return redirect("/")
    return render(request, "pin.html", profile=profile, saved=bool(saved))


@router.post("/me/pin")
def change_pin(
    request: Request, database: Database, profile: CurrentProfile, form: Form
) -> Response:
    if not profile:
        return redirect("/")
    remove = text(form, "action") == "remove"
    pin = text(form, "pin")
    if not remove and not _valid_pin(pin):
        return render(
            request, "pin.html", status=422, profile=profile, saved=False, error="error_pin_format"
        )
    pin_hash = None if remove else hash_secret(pin)
    with database:
        database.execute("UPDATE profiles SET pin_hash = ? WHERE id = ?", (pin_hash, profile["id"]))
        # Other devices have to enter the new PIN
        database.execute("DELETE FROM sessions WHERE profile_id = ?", (profile["id"],))
        return start_session(request, database, profile["id"], pin_hash, "/me/pin?saved=1")


@router.post("/me/keep")
def keep_profile(database: Database, profile: CurrentProfile) -> Response:
    """A guest keeps their profile: it is no longer deleted after 30 days."""
    if not profile:
        return redirect("/")
    with database:
        database.execute("UPDATE profiles SET is_guest = 0 WHERE id = ?", (profile["id"],))
    return redirect("/me?kept=1")
