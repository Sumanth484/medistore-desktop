"""Password hashing (Argon2id), opaque tokens and simple login rate limits."""

from __future__ import annotations

import hashlib
import secrets
import time
from collections import deque

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()
TOKEN_BYTES = 32

MIN_PASSWORD_LENGTH = 10


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Password must not be empty.")
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class LoginRateLimiter:
    """In-process sliding window limiter for admin login attempts."""

    def __init__(self, limit_per_minute: int) -> None:
        self._limit = max(1, limit_per_minute)
        self._attempts: dict[str, deque[float]] = {}

    def check(self, key: str) -> bool:
        """Return False when the key is over the limit."""
        now = time.monotonic()
        window = self._attempts.setdefault(key, deque())
        while window and now - window[0] > 60.0:
            window.popleft()
        return len(window) < self._limit

    def record(self, key: str) -> None:
        now = time.monotonic()
        self._attempts.setdefault(key, deque()).append(now)

    def clear(self, key: str) -> None:
        self._attempts.pop(key, None)
