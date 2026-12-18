"""PIN hashing, device tokens and login rate limits."""

import hashlib
import hmac
import secrets
import threading
import time
from collections.abc import Callable

_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_secret(secret: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${hashlib.scrypt(secret.encode(), salt=salt, **_SCRYPT).hex()}"


def verify_secret(secret: str, stored: str) -> bool:
    salt, expected = (bytes.fromhex(part) for part in stored.split("$"))
    return hmac.compare_digest(hashlib.scrypt(secret.encode(), salt=salt, **_SCRYPT), expected)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    # Tokens are long and random, so a fast hash is enough
    return hashlib.sha256(token.encode()).hexdigest()


class RateLimiter:
    """Allows a number of attempts per key within a time window. Kept in memory."""

    def __init__(
        self, attempts: int = 5, window: float = 300, clock: Callable[[], float] = time.monotonic
    ):
        self._attempts = attempts
        self._window = window
        self._clock = clock
        self._used: dict[object, list[float]] = {}
        self._lock = threading.Lock()

    def try_acquire(self, key: object) -> bool:
        """Count an attempt before it is checked, so parallel guesses can't get around the limit."""
        with self._lock:
            now = self._clock()
            recent = [t for t in self._used.get(key, []) if now - t < self._window]
            allowed = len(recent) < self._attempts
            if allowed:
                recent.append(now)
            self._used[key] = recent
            # Addresses whose attempts have all expired are forgotten, so the table can't grow
            self._used = {
                k: v for k, v in self._used.items() if k == key or now - v[-1] < self._window
            }
            return allowed

    def reset(self, key: object) -> None:
        with self._lock:
            self._used.pop(key, None)
