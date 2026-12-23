"""Signed JSON tokens for offline licence files and update packages.

A signed token is ``PREFIX.base64url(payload_json).base64url(ed25519_signature)``.
The signature covers the canonical JSON payload with sorted keys and no spaces.
Only the vendor holds the private key; the app holds the public key.
"""

from __future__ import annotations

import base64
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


class SignatureError(Exception):
    """A signed token is malformed or has a bad signature."""


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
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
    return f"{prefix}.{_b64encode(body)}.{_b64encode(signature)}"


def decode_signed_json(token: str, public_key_hex: str, prefix: str) -> dict[str, object]:
    """Check a token signature with an Ed25519 public key and return its payload."""
    cleaned = token.strip()
    parts = cleaned.split(".")
    if len(parts) != 3 or parts[0] != prefix:
        raise SignatureError("The signed file has an unknown format.")
    try:
        body = _b64decode(parts[1])
        signature = _b64decode(parts[2])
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
