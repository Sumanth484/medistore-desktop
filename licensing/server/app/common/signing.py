"""Canonical JSON plus Ed25519 signing for licences, devices and requests.

The format matches the desktop app: ``PREFIX.base64url(payload).base64url(signature)``.
The signature covers the canonical JSON payload with sorted keys and no spaces.
This module is a separate copy. The service never imports desktop code.
"""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

LICENCE_PREFIX = "MDL2"
DEVICE_PREFIX = "MDD1"
HEX_KEY_BYTES = 32


class SignatureError(Exception):
    """A signed token is malformed or has a bad signature."""


def b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def canonical_json(payload: dict[str, object]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def encode_signed_json(payload: dict[str, object], private_key_hex: str, prefix: str) -> str:
    """Sign a JSON payload with an Ed25519 private key and return a token."""
    private_key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_key_hex))
    body = canonical_json(payload)
    signature = private_key.sign(body)
    return f"{prefix}.{b64encode(body)}.{b64encode(signature)}"


def decode_signed_json(token: str, public_key_hex: str, prefix: str) -> dict[str, object]:
    """Check a token signature with an Ed25519 public key and return its payload."""
    cleaned = token.strip()
    parts = cleaned.split(".")
    if len(parts) != 3 or parts[0] != prefix:
        raise SignatureError("The signed file has an unknown format.")
    try:
        body = b64decode(parts[1])
        signature = b64decode(parts[2])
        public_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
    except (ValueError, TypeError) as exc:
        raise SignatureError("The signed file is damaged.") from exc
    try:
        public_key.verify(signature, body)
    except InvalidSignature as exc:
        raise SignatureError("The signature is not valid.") from exc
    try:
        payload = json.loads(body.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise SignatureError("The signed file is damaged.") from exc
    if not isinstance(payload, dict):
        raise SignatureError("The signed file has an unknown format.")
    return dict(payload)


def verify_ed25519(public_key_hex: str, signature_hex: str, message: bytes) -> bool:
    """Return True when signature_hex is a valid Ed25519 signature over message."""
    try:
        public_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
        signature = bytes.fromhex(signature_hex)
        public_key.verify(signature, message)
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True


def normalize_public_key(value: str) -> str | None:
    """Return a lower-case 64 character hex public key, or None when malformed."""
    cleaned = value.strip().lower()
    if len(cleaned) != HEX_KEY_BYTES * 2:
        return None
    try:
        if len(bytes.fromhex(cleaned)) != HEX_KEY_BYTES:
            return None
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(cleaned))
    except ValueError:
        return None
    return cleaned


def parse_utc(value: str) -> datetime | None:
    """Parse an ISO 8601 timestamp with a time zone and return UTC, else None."""
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC)


def utc_iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def license_request_message(payload: dict[str, object]) -> bytes:
    """Canonical bytes a device signs for an activation request."""
    body = {key: value for key, value in payload.items() if key != "request_signature"}
    return b"activate\n" + canonical_json(body)


def revalidate_message(method: str, path: str, timestamp: str, body: bytes) -> bytes:
    """Canonical bytes a device signs for a revalidation request."""
    body_hash = hashlib.sha256(body).hexdigest()
    return f"{method.upper()}\n{path}\n{timestamp}\n{body_hash}".encode()


def load_private_key_hex(signing_key_file: Path | None, signing_key_hex: str | None) -> str:
    """Load the signing private key from a file or an environment value."""
    value = ""
    if signing_key_file is not None:
        value = signing_key_file.read_text(encoding="ascii").strip()
    elif signing_key_hex:
        value = signing_key_hex.strip()
    if not value:
        raise RuntimeError(
            "Signing key is not configured. Set LICENSING_SIGNING_KEY_FILE or "
            "LICENSING_SIGNING_KEY_HEX."
        )
    try:
        raw = bytes.fromhex(value)
        if len(raw) != HEX_KEY_BYTES:
            raise ValueError("bad key length")
        Ed25519PrivateKey.from_private_bytes(raw)
    except (ValueError, TypeError) as exc:
        raise RuntimeError("Signing key is not a valid Ed25519 private key.") from exc
    return value.lower()


def public_key_from_private(private_key_hex: str) -> str:
    private_key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_key_hex))
    return private_key.public_key().public_bytes_raw().hex()
