"""Admin area: login, games and profiles."""

import hmac
import re
import sqlite3
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData, UploadFile

from casa_ludica import (
    api_tokens,
    bgdb,
    bgg,
    bgg_data,
    games,
    importer,
    loans,
    lobbies,
    matches,
    pairing,
    players,
    profiles,
)
from casa_ludica.covers import CoverError, delete_cover, save_cover
from casa_ludica.hidden_text import strip_hidden
from casa_ludica.security import hash_secret, hash_token, new_token, verify_secret
from casa_ludica.web import (
    ADMIN_COOKIE,
    ADMIN_SESSION_DAYS,
    Database,
    Form,
    IsAdmin,
    admin_secret,
    admin_session_hash,
    redirect,
    render,
    set_cookie,
    text,
)

MIN_PASSWORD, MAX_PASSWORD = 8, 200
SCORE = re.compile(r"[0-4](\.[05])?|5(\.0)?")  # 0 to 5 in steps of 0.5
NUMBER_FIELDS = {  # field: (lowest, highest)
    "min_players": (1, 99),
    "max_players": (1, 99),
    "min_minutes": (1, 1440),
    "max_minutes": (1, 1440),
    "min_age": (0, 99),
}

RowId = Annotated[int, Path(ge=1, lt=2**63)]
SOURCE_FIELDS = ("bgdb_id", "bgdb_slug")


def _require_admin(is_admin: IsAdmin) -> None:
    if not is_admin:
        raise HTTPException(303, headers={"Location": "/admin"})


public = APIRouter(prefix="/admin")
# Checked before anything else, so uploads from others are not even read
router = APIRouter(prefix="/admin", dependencies=[Depends(_require_admin)])


@public.get("")
def admin_home(request: Request, database: Database, is_admin: IsAdmin) -> Response:
    if is_admin:
        configured = bool(request.app.state.admin_password)
        return render(request, "admin/home.html", can_change_password=not configured)
    if admin_secret(request, database):
        return render(request, "admin/login.html")
    return render(request, "admin/setup.html")


@public.get("/login")
@public.get("/logout")
@public.get("/setup")
def reopened_form() -> Response:
    return redirect("/admin")


def _client(request: Request) -> str:
    return request.client.host if request.client else ""


def _may_try(request: Request) -> bool:
    """Limits each device, so one guest can't lock out the admin, and all devices together."""
    state = request.app.state
    return state.admin_limiter.try_acquire(_client(request)) and (
        state.admin_total_limiter.try_acquire("all")
    )


def _start_session(request: Request, database: sqlite3.Connection, secret: str) -> Response:
    """Sign this device in as admin. The caller commits."""
    token = new_token()
    database.execute(
        "DELETE FROM admin_sessions WHERE created_at <= datetime('now', ?)",
        (f"-{ADMIN_SESSION_DAYS} days",),
    )
    database.execute(
        "INSERT INTO admin_sessions (token_hash) VALUES (?)", (admin_session_hash(token, secret),)
    )
    response = redirect("/admin")
    max_age = ADMIN_SESSION_DAYS * 24 * 3600
    set_cookie(request, response, ADMIN_COOKIE, token, max_age=max_age)
    return response


@public.post("/setup")
def setup(request: Request, database: Database, form: Form) -> Response:
    """First start without a configured password: choose one, using the code from the log."""
    if admin_secret(request, database):
        return redirect("/admin")

    def failed(status: int, error: str) -> Response:
        return render(request, "admin/setup.html", status=status, error=error)

    if not _may_try(request):
        return failed(429, "error_too_many")
    code = text(form, "code").strip()
    if not hmac.compare_digest(code.encode(), request.app.state.setup_code.encode()):
        return failed(403, "error_setup_code")
    password = text(form, "password")
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        return failed(422, "error_password_length")
    password_hash = hash_secret(password)
    try:
        with database:
            database.execute("INSERT INTO admin_password VALUES (1, ?)", (password_hash,))
            response = _start_session(request, database, password_hash)
    except sqlite3.IntegrityError:  # someone else was faster
        return redirect("/admin")
    request.app.state.admin_limiter.reset(_client(request))
    return response


@public.post("/login")
def login(request: Request, database: Database, form: Form) -> Response:
    secret = admin_secret(request, database)
    if not secret:
        return redirect("/admin")
    if not _may_try(request):
        return render(request, "admin/login.html", status=429, error="error_too_many")
    password = text(form, "password")
    if request.app.state.admin_password:
        correct = hmac.compare_digest(password.encode(), secret.encode())
    else:
        correct = len(password) <= MAX_PASSWORD and verify_secret(password, secret)
    if not correct:
        return render(request, "admin/login.html", status=403, error="error_password_wrong")
    request.app.state.admin_limiter.reset(_client(request))
    with database:
        return _start_session(request, database, secret)


@public.post("/logout")
def logout(request: Request, database: Database) -> Response:
    token = request.cookies.get(ADMIN_COOKIE)
    secret = admin_secret(request, database)
    if token and secret:
        with database:
            database.execute(
                "DELETE FROM admin_sessions WHERE token_hash = ?",
                (admin_session_hash(token, secret),),
            )
    response = redirect("/admin")
    response.delete_cookie(ADMIN_COOKIE)
    return response


@router.get("/password")
def password_page(request: Request) -> Response:
    if request.app.state.admin_password:
        return redirect("/admin")
    return render(request, "admin/password.html")


@router.post("/password")
def change_password(request: Request, database: Database, form: Form) -> Response:
    if request.app.state.admin_password:
        return redirect("/admin")
    password = text(form, "password")
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        return render(request, "admin/password.html", status=422, error="error_password_length")
    password_hash = hash_secret(password)
    with database:
        database.execute("UPDATE admin_password SET password_hash = ?", (password_hash,))
        database.execute("DELETE FROM admin_sessions")
        return _start_session(request, database, password_hash)


# --- API tokens (D82) ------------------------------------------------------------------------


def _tokens_page(
    request: Request, database: sqlite3.Connection, status: int = 200, **context: object
) -> Response:
    sources = {s: api_tokens.source(request.app, database, s) for s in api_tokens.SERVICES}
    context.setdefault("bad_token", "")
    context.setdefault("saved", "")
    context.setdefault("new_api_key", "")
    context.setdefault("api_key_env", "")
    context.setdefault("api_key_rotated", False)
    access = database.execute("SELECT created_at FROM api_access").fetchone()
    context["api_access_since"] = access["created_at"] if access else None
    return render(
        request,
        "admin/tokens.html",
        status=status,
        sources=sources,
        services=api_tokens.SERVICES,
        **context,
    )


@router.get("/tokens")
def tokens_page(request: Request, database: Database, saved: str = "") -> Response:
    messages = ("saved", "removed", "revoked")
    return _tokens_page(request, database, saved=saved if saved in messages else "")


@router.post("/api-access")
def create_api_key(request: Request, database: Database) -> Response:
    """A new key for scripts (D83); it replaces (rotates) the old one and is shown only once."""
    key = new_token()
    rotated = database.execute("SELECT 1 FROM api_access").fetchone() is not None
    with database:
        database.execute(
            "INSERT INTO api_access (id, key_hash) VALUES (1, ?) ON CONFLICT (id) DO UPDATE"
            " SET key_hash = excluded.key_hash, created_at = CURRENT_TIMESTAMP",
            (hash_token(key),),
        )
    site = str(request.base_url).rstrip("/")
    env_lines = f"CASA_LUDICA_URL={site}\nCASA_LUDICA_API_KEY={key}\n"
    return _tokens_page(
        request, database, new_api_key=key, api_key_env=env_lines, api_key_rotated=rotated
    )


@router.post("/api-access/revoke")
def revoke_api_key(database: Database) -> Response:
    with database:
        database.execute("DELETE FROM api_access")
    return redirect("/admin/tokens?saved=revoked")


@router.post("/tokens/{service}")
def save_token(request: Request, database: Database, form: Form, service: str) -> Response:
    if service not in api_tokens.SERVICES:
        raise HTTPException(404)
    if text(form, "action") == "remove":
        removed = api_tokens.remove(database, service)
        api_tokens.apply(request.app, database)
        return redirect("/admin/tokens?saved=removed" if removed else "/admin/tokens")
    token = text(form, "token").strip()
    if not api_tokens.TOKEN.fullmatch(token):
        return _tokens_page(request, database, status=422, bad_token=service)
    api_tokens.save(database, service, token)
    api_tokens.apply(request.app, database)
    return redirect("/admin/tokens?saved=saved")


# --- Games -----------------------------------------------------------------------------------


def _possible_bases(database: sqlite3.Connection, game_id: int | None) -> list[sqlite3.Row]:
    """Games an expansion can belong to. Empty if this game has expansions itself."""
    rows = games.all_games(database)
    if any(row["base_game_id"] == game_id for row in rows if game_id):
        return []
    return [row for row in rows if not row["base_game_id"] and row["id"] != game_id]


MAX_NEW_TAGS = 20


def _tag_names(typed: str) -> tuple[str, ...] | None:
    """Tag names, one per line (BGG names can contain commas), or None if one can't be used."""
    names = [" ".join(name.split()) for name in typed.splitlines()]
    names = list(dict.fromkeys(name for name in names if name))
    usable = all(len(name) <= 60 and name.isprintable() for name in names)
    return tuple(names) if usable and len(names) <= MAX_NEW_TAGS else None


def _render_form(
    request: Request,
    database: sqlite3.Connection,
    game: sqlite3.Row | None,
    values: dict[str, str],
    strengths: dict[int, float],
    chosen_tags: set[int],
    **context: object,
) -> Response:
    context = {
        "photo_again": False,
        "new_tags": "",
        "category_tags": "",
        "title_choices": [],
        "source_error": None,
        "already_owned": None,
        "bgg_cover": False,
        "errors": {},
        **context,
    }
    groups, other_tags = games.tag_groups(database)
    barcodes = (
        database.execute(
            "SELECT ean FROM barcodes WHERE game_id = ? ORDER BY ean", (game["id"],)
        ).fetchall()
        if game
        else []
    )
    return render(
        request,
        "admin/game.html",
        game=game,
        bgg_enabled=request.app.state.bgg.enabled,
        bgg_link=bgg_data.linked(database, game["id"]) if game else None,
        upc_match=bgg_data.upc_match(database, game["id"]) if game else None,
        values=values,
        traits=games.all_traits(database),
        strengths=strengths,
        chosen_tags=chosen_tags,
        tag_groups=groups,
        other_tags=other_tags,
        bases=_possible_bases(database, game["id"] if game else None),
        limits=NUMBER_FIELDS,
        barcodes=[row["ean"] for row in barcodes],
        **context,
    )


@router.get("/games")
def reopened_game_form() -> Response:
    return redirect("/admin/games/new")


@router.get("/games/new")
def new_game(
    request: Request,
    database: Database,
    bgdb_id: str = "",
    ean: str = "",
    bgg: str = "",
    title: Annotated[str, Query(max_length=200)] = "",
) -> Response:
    """An empty form, or one filled in from BGDB for the admin to check. With a barcode and the
    BGG game the admin chose from GameUPC's suggestions, that choice is kept with the game."""
    values = dict.fromkeys((*NUMBER_FIELDS, *SOURCE_FIELDS, "title", "description_de"), "")
    code = bgdb.valid_ean(ean) or ""
    values |= {"description_en": "", "base_game_id": "", "ean": code}
    values["upc_bgg_id"] = _chosen_match(request, code, bgg)
    if not bgdb_id:
        values["title"] = " ".join(title.split())[:120] if title.isprintable() else ""
        return _render_form(request, database, None, values, {}, set())
    try:
        game = request.app.state.bgdb.game(bgdb_id, importer.LANGUAGE)
    except bgdb.BgdbError as error:
        return _render_form(request, database, None, values, {}, set(), source_error=error)
    imported = importer.from_bgdb(database, game)
    owned = importer.collection_ids(database).get(imported.values["bgdb_id"])
    if not values["upc_bgg_id"] and not owned:  # paired for the cover (D97), or after saving
        pairing.remember(request.app.state.bgg, imported.values["bgdb_id"], game)
    bgg_cover = pairing.remembered(imported.values["bgdb_id"])
    return _render_form(
        request,
        database,
        None,
        values | imported.values,
        imported.strengths,
        imported.chosen_tags,
        new_tags="\n".join(imported.new_tags),
        category_tags="\n".join(imported.category_tags),
        title_choices=imported.title_choices,
        already_owned=games.find_game(database, owned) if owned else None,
        bgg_cover=bgg_cover,
    )


@router.get("/games/new/cover")
async def bgg_cover(
    request: Request, bgdb_id: Annotated[str, Query(max_length=100)] = ""
) -> Response:
    """BGG's cover for a game chosen from a title search, for its form; empty without one."""
    picture = await run_in_threadpool(pairing.cover, request.app, bgdb_id)
    if picture is None:
        return Response(status_code=204)
    body, ending = picture
    kind = {e: k for k, e in bgg.IMAGE_TYPES.items()}[ending]
    headers = {"Cache-Control": "private, max-age=600", "X-Content-Type-Options": "nosniff"}
    return Response(body, media_type=kind, headers=headers)


@router.get("/games/{game_id}")
def edit_game(request: Request, database: Database, game_id: RowId) -> Response:
    game = games.find_game(database, game_id)
    if not game:
        return redirect("/games")
    values = {key: "" if game[key] is None else str(game[key]) for key in game.keys()}  # noqa: SIM118
    return _render_form(
        request,
        database,
        game,
        values,
        games.strengths(database, game_id),
        games.tags_of(database, game_id),
    )


@router.post("/games")
def create_game(request: Request, database: Database, form: Form) -> Response:
    return _save_game(request, database, form, None)


@router.post("/games/{game_id}")
def update_game(request: Request, database: Database, form: Form, game_id: RowId) -> Response:
    game = games.find_game(database, game_id)
    return _save_game(request, database, form, game) if game else redirect("/games")


def _save_game(
    request: Request, database: sqlite3.Connection, form: FormData, game: sqlite3.Row | None
) -> Response:
    values = {
        field: text(form, field).strip().replace("\r\n", "\n")
        for field in (*NUMBER_FIELDS, "title", "description_de", "description_en", "base_game_id")
    }
    # Only new games take their source and barcode from the form
    sources = {field: text(form, field) for field in SOURCE_FIELDS} if not game else {}
    sources = {f: v if bgdb.GAME_ID.fullmatch(v) else "" for f, v in sources.items()}
    values |= sources
    ean = bgdb.valid_ean(text(form, "ean")) if not game else None
    values["ean"] = ean or ""
    upc_bgg_id = _chosen_match(request, values["ean"], text(form, "upc_bgg_id")) if ean else ""
    values["upc_bgg_id"] = upc_bgg_id
    removed_barcodes = {v for v in form.getlist("remove_barcode") if isinstance(v, str)}
    category_text = text(form, "category_tags")
    categories = _tag_names(category_text) or ()
    strengths = {}
    unrated = set()  # levels to remove: "not rated" ticked (D86)
    for trait in games.all_traits(database):
        strength = text(form, f"trait-{trait['id']}")
        if trait["kind"] != "level" or not SCORE.fullmatch(strength):
            continue
        if text(form, f"unrated-{trait['id']}"):
            unrated.add(trait["id"])
        else:
            strengths[trait["id"]] = float(strength)
    chosen_tags = {
        int(v) for v in form.getlist("tag") if isinstance(v, str) and v.isdecimal() and len(v) < 19
    }
    typed = text(form, "new_tags")
    new_tags = _tag_names(typed)
    photo = form.get("photo")
    photo = photo if isinstance(photo, UploadFile) and photo.filename else None

    def failed(problems: dict[str, str]) -> Response:
        """The form again, with every problem by field (D101). Browsers can't keep a chosen
        file, so it says that the photo has to be chosen again."""
        return _render_form(
            request,
            database,
            game,
            values,
            strengths,
            chosen_tags,
            status=422,
            new_tags=typed,
            category_tags=category_text,
            errors=problems,
            photo_again=photo is not None,
            bgg_cover=not game and pairing.remembered(values.get("bgdb_id", "")),
        )

    problems: dict[str, str] = {}
    # Hidden characters go before the check, so a title of only those counts as empty (D116)
    title = " ".join(strip_hidden(values["title"]).split())
    if not 1 <= len(title) <= 120 or not title.isprintable():
        problems["title"] = "error_title"
    numbers = {}
    for field, (lowest, highest) in NUMBER_FIELDS.items():
        value = values[field] or ("0" if field == "min_age" else "")
        if not re.fullmatch(r"[0-9]{1,4}", value) or not lowest <= int(value) <= highest:
            problems[field] = f"error_{field.split('_')[1]}"
        else:
            numbers[field] = int(value)
    for kind in ("players", "minutes"):
        low, high = numbers.get(f"min_{kind}"), numbers.get(f"max_{kind}")
        if low is not None and high is not None and low > high:
            problems[f"max_{kind}"] = f"error_{kind}"
    for field in ("description_de", "description_en"):
        if len(values[field]) > 5000:
            problems[field] = "error_description"
    if new_tags is None:
        problems["new_tags"] = "error_tags"
    if problems:
        return failed(problems)

    covers = request.app.state.covers
    new_cover = None
    if photo:
        try:
            new_cover = save_cover(photo.file, covers)
        except CoverError:
            return failed({"photo": "error_photo"})
    remove_cover = bool(text(form, "remove_photo")) and not new_cover
    row: dict[str, object] = {field: value or None for field, value in sources.items()}
    row |= {
        "title": title,
        **numbers,
        "description_de": values["description_de"],
        "description_en": values["description_en"],
    }
    old_cover = None
    try:
        with database:
            # Lock first, then look again: another device may have changed the game meanwhile
            database.execute("BEGIN IMMEDIATE")
            if game:
                current = games.find_game(database, game["id"])
                if not current:
                    raise games.GameGoneError
                old_cover = current["cover"]
            base = values["base_game_id"]
            allowed = {str(b["id"]) for b in _possible_bases(database, game and game["id"])}
            if base and base not in allowed:
                raise games.InvalidBaseError
            row["base_game_id"] = int(base) if base else None
            row["cover"] = None if remove_cover else new_cover or old_cover
            game_id = games.save_game(
                database,
                game["id"] if game else None,
                row,
                strengths,
                chosen_tags,
                new_tags,
                category_tags=set(categories) & set(new_tags),
            )
            database.executemany(
                "DELETE FROM game_traits WHERE game_id = ? AND trait_id = ?",
                [(game_id, trait_id) for trait_id in unrated],
            )
            owns_barcode = False
            if ean:  # a barcode already saved for another game stays with that one
                database.execute(
                    "INSERT INTO barcodes (ean, game_id) VALUES (?, ?) ON CONFLICT DO NOTHING",
                    (ean, game_id),
                )
                owner = importer.game_with_barcode(database, ean)
                owns_barcode = owner is not None and owner["id"] == game_id
            database.executemany(
                "DELETE FROM barcodes WHERE ean = ? AND game_id = ?",
                [(value, game_id) for value in removed_barcodes],
            )
    except BaseException as error:
        delete_cover(new_cover, covers)
        if isinstance(error, games.InvalidBaseError):
            return failed({"base_game_id": "error_base"})
        if isinstance(error, games.GameGoneError):
            return redirect("/games")
        raise
    if new_cover or remove_cover:
        delete_cover(old_cover, covers)
    # A match goes with its barcode (D89), and can be removed on its own
    for removed in removed_barcodes:
        bgg_data.remove_upc_match(database, game_id, removed)
    if game and text(form, "remove_upc_match"):
        bgg_data.remove_upc_match(database, game_id)
    if ean and upc_bgg_id and owns_barcode:
        matches.keep(request.app, game_id, ean, int(upc_bgg_id))
    elif not game and sources.get("bgdb_id"):  # BGG's game for it, where it's clear (D96)
        pairing.link_after_saving(request.app, game_id, sources["bgdb_id"])
    return redirect(f"/games/{game_id}")


def _chosen_match(request: Request, ean: str, bgg_id: str) -> str:
    """The BGG id chosen from GameUPC's suggestions for this barcode. Whether GameUPC really
    offered it is checked again when the match is kept (matches.py)."""
    if not ean or not request.app.state.gameupc.enabled:
        return ""
    return bgg_id if bgg_id.isdecimal() and len(bgg_id) <= 9 and int(bgg_id) > 0 else ""


@router.get("/games/{game_id}/delete")
def confirm_delete_game(request: Request, database: Database, game_id: RowId) -> Response:
    game = games.find_game(database, game_id)
    if not game:
        return redirect("/games")
    expansions = games.expansions(database, game_id)
    return render(request, "admin/delete_game.html", game=game, expansions=expansions)


@router.post("/games/{game_id}/delete")
def delete_game(request: Request, database: Database, game_id: RowId) -> Response:
    try:
        with database:
            database.execute("BEGIN IMMEDIATE")
            affected = lobbies.deleting_game(database, game_id)
            bgg_cover = database.execute(
                "SELECT cover, thumbnail FROM bgg_games WHERE game_id = ?", (game_id,)
            ).fetchone()
            deleted = database.execute(
                "DELETE FROM games WHERE id = ? RETURNING cover", (game_id,)
            ).fetchone()
            games.drop_unused_tags(database)
            lobbies.games_deleted(database, affected)
    except sqlite3.IntegrityError:  # it has expansions; the page explains it
        return redirect(f"/admin/games/{game_id}/delete")
    if deleted:
        delete_cover(deleted["cover"], request.app.state.covers)
        bgg_data.forget_covers(request.app.state.covers, bgg_cover)
    return redirect("/games")


@router.post("/games/{game_id}/lend")
def lend_game(database: Database, form: Form, game_id: RowId) -> Response:
    """Lends a game to someone with a profile; it isn't suggested until it's back (D102)."""
    borrower = text(form, "profile_id")
    if borrower.isascii() and borrower.isdecimal() and 0 < int(borrower) < 2**63:
        loans.lend(database, game_id, int(borrower))
    return redirect(f"/games/{game_id}")


@router.post("/games/{game_id}/return")
def return_game(database: Database, game_id: RowId) -> Response:
    loans.give_back(database, game_id)
    return redirect(f"/games/{game_id}")


# --- Profiles --------------------------------------------------------------------------------


@router.get("/profiles")
def list_profiles(request: Request, database: Database) -> Response:
    profiles = database.execute("SELECT * FROM profiles ORDER BY name_key").fetchall()
    return render(request, "admin/profiles.html", profiles=profiles)


@router.get("/profiles/{profile_id}")
def manage_profile(request: Request, database: Database, profile_id: RowId) -> Response:
    target = database.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    if not target:
        return redirect("/admin/profiles")
    traits, levels = profiles.answers(database, profile_id)
    return render(
        request,
        "admin/profile.html",
        target=target,
        # Read only (D131): only the person changes their answers
        chosen={
            choice: [trait for trait in traits if trait["choice"] == choice]
            for choice in (2, 1, -1)
        },
        levels=[level for level in levels if level["level"]],
        max_minutes=profiles.MAX_MINUTES,
        borrowed=loans.borrowed_by(database, profile_id),
        guest_days=profiles.GUEST_DAYS,
        age=players.age(target["birth_date"]),
        today=date.today().isoformat(),
        error="error_birth_date_admin"
        if request.query_params.get("error") == "birth_date"
        else None,
    )


@router.post("/profiles/{profile_id}")
def change_profile(request: Request, database: Database, form: Form, profile_id: RowId) -> Response:
    action = text(form, "action")
    with database:
        if action == "remove_pin":
            database.execute("UPDATE profiles SET pin_hash = NULL WHERE id = ?", (profile_id,))
            request.app.state.pin_limiter.reset(profile_id)
        elif action == "birth_date":  # (D124)
            try:
                born = profiles.clean_birth_date(text(form, "birth_date"))
            except ValueError:
                return redirect(f"/admin/profiles/{profile_id}?error=birth_date")
            profiles.save_birth_date(database, profile_id, born)
            return redirect(f"/admin/profiles/{profile_id}")
        elif action == "keep":
            # As when the guest keeps it: no longer deleted after 30 days (D110)
            database.execute("UPDATE profiles SET is_guest = 0 WHERE id = ?", (profile_id,))
        elif action == "delete":
            # Not while they have a game of ours: who has it would be lost (D102)
            if loans.borrowed_by(database, profile_id):
                return redirect(f"/admin/profiles/{profile_id}")
            # Their lobbies pass to someone else and open pages refresh
            for (lobby_id,) in database.execute(
                "SELECT lobby_id FROM lobby_members WHERE profile_id = ?", (profile_id,)
            ).fetchall():
                lobbies.remove_member(database, lobby_id, profile_id)
            database.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
    return redirect("/admin/profiles")
