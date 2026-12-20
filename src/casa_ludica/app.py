"""Web application. Start it with: uvicorn --factory casa_ludica.app:create_app"""

import logging
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from casa_ludica import (
    admin,
    api,
    api_tokens,
    backups,
    bgdb,
    bgg,
    bgg_admin,
    bgg_data,
    db,
    finder,
    games,
    gameupc,
    history,
    i18n,
    lobbies,
    locations_admin,
    matches,
    profiles,
    suggest,
    traits_admin,
    welcome,
)
from casa_ludica.security import RateLimiter
from casa_ludica.web import (
    LANGUAGE_COOKIE,
    Form,
    redirect,
    refuse_other_sites,
    set_cookie,
    text,
)

PACKAGE_DIR = Path(__file__).parent


def _configured_admin_password() -> str | None:
    """From the environment, or from a mounted secret file."""
    if file := os.environ.get("CASA_LUDICA_ADMIN_PASSWORD_FILE"):
        password = Path(file).read_text(encoding="utf-8").strip("\r\n")
        if not password:
            raise ValueError(f"The admin password file {file} is empty")
        return password
    return os.environ.get("CASA_LUDICA_ADMIN_PASSWORD") or None


def _announce_setup(database: Path, code: str) -> None:
    with closing(db.connect(database)) as connection:
        if connection.execute("SELECT 1 FROM admin_password").fetchone():
            return
    logging.getLogger("uvicorn.error").warning(
        "No admin password yet. Open /admin and choose one with this setup code: %s", code
    )


def create_app(data_dir: Path | None = None) -> FastAPI:
    data_dir = data_dir or Path(os.environ.get("CASA_LUDICA_DATA", "data"))
    database = data_dir / "casa-ludica.db"
    expected_schema = db.migrate(database)
    with closing(db.connect(database)) as connection, connection:
        lobbies.remove_old_guests(connection)
    covers = data_dir / "covers"
    covers.mkdir(exist_ok=True)
    bgg_data.forget_upc_pictures(covers)

    app = FastAPI(
        title="Casa Ludica",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        dependencies=[Depends(refuse_other_sites)],
        lifespan=backups.lifespan(database),
    )

    @app.middleware("http")
    async def limit_api_bodies(request: Request, call_next: Any) -> Response:
        """FastAPI reads a JSON body before checking the key, so its size is checked first."""
        if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD"):
            length = request.headers.get("content-length", "")
            # A DELETE carries no body; without a length or chunks there is nothing to read
            bodiless = request.method == "DELETE" and "transfer-encoding" not in request.headers
            if not length and bodiless:
                return await call_next(request)
            if not length.isdecimal():
                return JSONResponse({"detail": "Content-Length is needed"}, status_code=411)
            # A cover is a photo; everything else is small JSON
            photo = request.method == "PUT" and request.url.path.endswith("/cover")
            if int(length) > (api.MAX_COVER if photo else api.MAX_BODY):
                return JSONResponse({"detail": "The request is too large"}, status_code=413)
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Response:
        """No other site may show these pages in a frame or learn their addresses (D109).
        Added last, so it is the outermost and also covers the API's own refusals."""
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    app.state.database = database
    app.state.covers = covers
    app.state.pin_limiter = RateLimiter()
    # Enough for a game night's guests behind one address; the browser tests raise it (D109)
    app.state.profile_limiter = RateLimiter(
        attempts=max(1, int(os.environ.get("CASA_LUDICA_NEW_PROFILES", "20"))), window=600
    )
    app.state.admin_limiter = RateLimiter()
    app.state.admin_total_limiter = RateLimiter(attempts=50)
    app.state.api_limiter = RateLimiter(attempts=20)
    app.state.admin_password = _configured_admin_password()
    app.state.server_tokens = {
        "bgdb": bgdb.configured_token(),
        "bgg": bgg.configured_token(),
        "gameupc": gameupc.configured_token(),
    }
    app.state.bgdb = bgdb.Client(os.environ.get("CASA_LUDICA_BGDB_URL") or bgdb.API)
    # Switched off without a token; then no page shows anything of BGG
    app.state.bgg = bgg.Client(os.environ.get("CASA_LUDICA_BGG_URL") or bgg.API)
    # Barcodes go to GameUPC first, but only with an own key (D89)
    app.state.gameupc = gameupc.Client(os.environ.get("CASA_LUDICA_GAMEUPC_URL") or gameupc.API)
    # Slow work after a page is answered, such as fetching covers; tests run it at once
    app.state.run_later = matches.run_in_background
    # A token saved in the admin area wins over the server's (D82)
    with closing(db.connect(database)) as connection:
        api_tokens.apply(app, connection)
    # How long one live-update connection stays open before the browser reconnects
    app.state.lobby_stream_seconds = 300
    app.state.setup_code = secrets.token_hex(4)
    if not app.state.admin_password:
        _announce_setup(database, app.state.setup_code)
    app.mount("/static", StaticFiles(directory=PACKAGE_DIR / "static"), name="static")
    app.mount("/covers", StaticFiles(directory=covers), name="covers")
    app.include_router(api.router)
    app.include_router(profiles.router)
    app.include_router(welcome.router)
    app.include_router(games.router)
    app.include_router(suggest.router)
    app.include_router(lobbies.router)
    app.include_router(history.router)
    app.include_router(admin.public)
    # Before the admin routes, whose /admin/games/{game_id} would take /admin/games/find
    app.include_router(finder.router)
    app.include_router(bgg_admin.router)
    app.include_router(admin.router)
    app.include_router(traits_admin.router)
    app.include_router(locations_admin.router)

    @app.get("/language")
    @app.get("/leave")
    def reopened_form() -> Response:
        return redirect("/")

    @app.post("/language")
    def change_language(request: Request, form: Form) -> Response:
        # Only paths on this site: "//host" and "/\host" would lead elsewhere
        target = text(form, "next")
        if not target.startswith("/") or target[1:2] in ("/", "\\") or not target.isprintable():
            target = "/"
        response = redirect(target)
        if (language := text(form, "language")) in i18n.LANGUAGES:
            set_cookie(request, response, LANGUAGE_COOKIE, language)
        return response

    @app.get("/healthz")
    def healthz() -> dict[str, str | int]:
        try:
            with closing(db.connect(database)) as connection:
                schema = db.schema_version(connection)
        except sqlite3.Error as error:
            raise HTTPException(503, "Database is not available") from error
        if schema != expected_schema:
            raise HTTPException(503, "Database has an unexpected schema")
        return {"status": "ok", "schema": schema}

    return app
