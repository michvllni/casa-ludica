"""API tokens for GameUPC, BGDB and BGG (D82, D89).

A token saved in the admin area wins; without one, the server's setting (a secret file or an
environment variable) is used. Changes reach the running clients at once.
"""

import re
import sqlite3

from fastapi import FastAPI

SERVICES = ("gameupc", "bgdb", "bgg")
# Visible ASCII only: a token goes into an HTTP header
TOKEN = re.compile(r"[\x21-\x7e]{8,500}")


def saved(database: sqlite3.Connection) -> dict[str, str]:
    return {row["service"]: row["token"] for row in database.execute("SELECT * FROM api_tokens")}


def save(database: sqlite3.Connection, service: str, token: str) -> None:
    with database:
        database.execute(
            "INSERT INTO api_tokens (service, token) VALUES (?, ?)"
            " ON CONFLICT (service) DO UPDATE SET token = excluded.token",
            (service, token),
        )
    _forget_old(database)


def remove(database: sqlite3.Connection, service: str) -> bool:
    """Whether a saved key was removed."""
    with database:
        removed = database.execute("DELETE FROM api_tokens WHERE service = ?", (service,)).rowcount
    _forget_old(database)
    return bool(removed)


def _forget_old(database: sqlite3.Connection) -> None:
    # A replaced or removed key would linger in the file's free space and in the write-ahead log,
    # and so in the backups
    database.execute("VACUUM")
    database.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def source(app: FastAPI, database: sqlite3.Connection, service: str) -> str:
    """Where the token in use comes from: "saved", "server" or "none"."""
    if service in saved(database):
        return "saved"
    return "server" if app.state.server_tokens.get(service) else "none"


def apply(app: FastAPI, database: sqlite3.Connection) -> None:
    """Gives each client the token that wins."""
    tokens = saved(database)
    for service in SERVICES:
        client = getattr(app.state, service)
        token = tokens.get(service) or app.state.server_tokens.get(service)
        if client.token != token:
            client.use_token(token)
