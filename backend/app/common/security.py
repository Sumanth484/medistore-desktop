"""Password hashing (Argon2id) and opaque session tokens."""

from __future__ import annotations

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()
TOKEN_BYTES = 32


def hash_password(password: str) -> str:
    """Return an Argon2id hash of password."""
    if not password:
        raise ValueError("Password must not be empty.")
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Return True when password matches the stored Argon2id hash."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Return True when the stored hash uses older Argon2 settings."""
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def new_session_token() -> str:
    """Return a random opaque session token for the client."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_session_token(token: str) -> str:
    """Return the SHA-256 hex digest stored in the sessions table."""
    return hashlib.sha256(token.encode("ascii")).hexdigest()
