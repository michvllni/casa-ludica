"""Shared pieces of the web pages: database access, the current profile and rendering."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from jinja2 import StrictUndefined, pass_context
from starlette.datastructures import FormData

from casa_ludica import bgdb, bgg, db, i18n
from casa_ludica.security import hash_token

SESSION_COOKIE = "session"
LANGUAGE_COOKIE = "language"
ADMIN_COOKIE = "admin"
ADMIN_SESSION_DAYS = 7
MAX_UPLOAD = 25 * 1024 * 1024
MAX_FORM = 64 * 1024  # forms without a file, such as the guest answers
COOKIE_MAX_AGE = 400 * 24 * 3600  # the longest browsers allow

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.undefined = StrictUndefined


def _trait_name(context, slug: str) -> str:
    row = context["traits"][slug]
    return row[f"name_{context['language']}"]


MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip


def _day(context, iso: str) -> str:
    """A date from the database (2026-12-18) as people write it: 18.12.2026 or 18 December 2026."""
    year, month, day = (int(part) for part in iso.split("-"))
    if context["language"] == "de":
        return f"{day}.{month}.{year}"
    return f"{day} {MONTHS[month - 1]} {year}"


templates.env.filters["trait_name"] = pass_context(_trait_name)
templates.env.filters["day"] = pass_context(_day)
templates.env.filters["id"] = id
templates.env.globals["bgdb_page"] = bgdb.game_page
templates.env.globals["bgg_page"] = bgg.game_page
templates.env.globals["bgg_site"] = bgg.SITE
# Player ids to their names, given the page's players by id
templates.env.filters["names"] = lambda ids, players: ", ".join(players[i].name for i in ids)


def refuse_other_sites(request: Request) -> None:
    """Other websites must not submit forms here, for example to switch this device's profile."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    site = request.headers.get("sec-fetch-site")
    origin = request.headers.get("origin")
    if site:
        allowed = site in ("same-origin", "none")
    else:  # browsers leave it out on plain http
        allowed = not origin or urlsplit(origin).netloc == request.headers.get("host")
    if not allowed:
        raise HTTPException(403, "Request from another site")


def _database(request: Request) -> Iterator[sqlite3.Connection]:
    with closing(db.connect(request.app.state.database)) as connection:
        yield connection


Database = Annotated[sqlite3.Connection, Depends(_database)]


async def _read_form(request: Request, limit: int, files: int) -> FormData:
    length = request.headers.get("content-length", "")
    if not length.isdecimal():
        raise HTTPException(411)
    if int(length) > limit:
        raise HTTPException(413, "The request is too large")
    return await request.form(max_files=files)


async def _form(request: Request) -> FormData:
    return await _read_form(request, MAX_UPLOAD, files=1)


async def _small_form(request: Request) -> FormData:
    return await _read_form(request, MAX_FORM, files=0)


Form = Annotated[FormData, Depends(_form)]
SmallForm = Annotated[FormData, Depends(_small_form)]


def may_add_profile(request: Request, database: sqlite3.Connection, key: str) -> bool:
    """New profiles per address are limited, so a script can't fill the list (D109). A name
    that is taken doesn't count: that fails anyway, and the person just picks another one."""
    if database.execute("SELECT 1 FROM profiles WHERE name_key = ?", (key,)).fetchone():
        return True
    address = request.client.host if request.client else ""
    return request.app.state.profile_limiter.try_acquire(address)


def _current_profile(request: Request, database: Database) -> sqlite3.Row | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    return database.execute(
        "SELECT profiles.* FROM sessions JOIN profiles ON profiles.id = profile_id"
        " WHERE token_hash = ?",
        (hash_token(token),),
    ).fetchone()


CurrentProfile = Annotated[sqlite3.Row | None, Depends(_current_profile)]


def admin_secret(request: Request, database: sqlite3.Connection) -> str | None:
    """The configured password or the hash of the stored one; None if neither exists."""
    if request.app.state.admin_password:
        return request.app.state.admin_password
    row = database.execute("SELECT password_hash FROM admin_password").fetchone()
    return row[0] if row else None


def admin_session_hash(token: str, secret: str) -> str:
    # Includes the password, so changing it ends all admin sessions
    return hash_token(f"{token}\0{secret}")


def _is_admin(request: Request, database: Database) -> bool:
    token = request.cookies.get(ADMIN_COOKIE)
    secret = admin_secret(request, database) if token else None
    if not token or not secret:
        return False
    found = database.execute(
        "SELECT 1 FROM admin_sessions WHERE token_hash = ? AND created_at > datetime('now', ?)",
        (admin_session_hash(token, secret), f"-{ADMIN_SESSION_DAYS} days"),
    ).fetchone()
    return found is not None


IsAdmin = Annotated[bool, Depends(_is_admin)]


def text(form: FormData, field: str) -> str:
    """A form field as text; missing fields and uploaded files count as empty."""
    value = form.get(field)
    return value if isinstance(value, str) else ""


def _bgg_enabled(request: Request) -> bool:
    client = getattr(request.app.state, "bgg", None)
    return bool(client and client.enabled)


def _bgg_covers(request: Request) -> tuple[dict[int, str], bool, bool]:
    """BGG's small covers by game, shown where a game has no photo of its own; whether any game
    has BGG data, which every page then credits (BGG rules in PROJECT.md); and whether a game
    has a match from GameUPC (D89)."""
    try:
        with closing(db.connect(request.app.state.database)) as connection:
            linked = connection.execute(
                "SELECT game_id, coalesce(thumbnail, cover) AS small FROM bgg_games"
            ).fetchall()
            matched = connection.execute("SELECT 1 FROM upc_matches LIMIT 1").fetchone()
    except sqlite3.Error, AttributeError:  # no database yet
        return {}, False, False
    small = {row["game_id"]: row["small"] for row in linked if row["small"]}
    return small, bool(linked), matched is not None


def render(request: Request, template: str, status: int = 200, **context: object) -> HTMLResponse:
    language = i18n.choose_language(
        request.cookies.get(LANGUAGE_COOKIE), request.headers.get("accept-language", "")
    )
    bgg_covers, bgg_used, upc_matched = _bgg_covers(request)
    upc = getattr(request.app.state, "gameupc", None)
    return templates.TemplateResponse(
        request,
        template,
        {
            "language": language,
            "t": i18n.translator(language),
            "number": i18n.number_formatter(language),
            "error": None,
            "bgg_covers": bgg_covers,
            "bgg_used": bgg_used or _bgg_enabled(request),
            "gameupc_used": upc_matched or bool(upc and upc.enabled),
            **context,
        },
        status_code=status,
        # Pages depend on the device's profile and language
        headers={"Cache-Control": "no-store"},
    )


def redirect(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


def set_cookie(
    request: Request, response: Response, name: str, value: str, max_age: int = COOKIE_MAX_AGE
) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )


def query_number(value: str, lowest: float, highest: float, step: float = 1) -> float | None:
    """A number from the address, or None if it is missing or out of range."""
    try:
        number = float(value)
    except ValueError:
        return None
    if not lowest <= number <= highest or (number / step) % 1:
        return None
    return number
