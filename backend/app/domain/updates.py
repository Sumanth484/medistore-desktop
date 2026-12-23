"""Offline update package verification.

An update package file is a signed JSON document made by the vendor tool. The
app checks the signature and compares the version with the running app. The
installer itself replaces the program files; shop data stays outside them.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.common.signing import SignatureError, decode_signed_json
from app.config import Settings
from app.domain.errors import InvalidInputError

UPDATE_PREFIX = "MDU1"


class UpdatePayload(BaseModel):
    """Fields inside a signed update package file."""

    model_config = ConfigDict(extra="ignore")

    version: str = Field(min_length=1, max_length=30)
    released_at: str = Field(min_length=1, max_length=40)
    notes: str = Field(default="", max_length=2000)
    sha256: str = Field(default="", max_length=64)
    url: str = Field(default="", max_length=500)


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    released_at: str
    notes: str
    sha256: str
    url: str
    current_version: str
    is_newer: bool


def _version_parts(version: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in version.strip().split("."):
        digits = "".join(char for char in piece if char.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer_version(candidate: str, current: str) -> bool:
    """Return True when candidate is a higher dotted version than current."""
    candidate_parts = _version_parts(candidate)
    current_parts = _version_parts(current)
    length = max(len(candidate_parts), len(current_parts))
    padded_candidate = candidate_parts + (0,) * (length - len(candidate_parts))
    padded_current = current_parts + (0,) * (length - len(current_parts))
    return padded_candidate > padded_current


def verify_update_package(settings: Settings, package_text: str) -> UpdateInfo:
    """Check an update package signature and return its details."""
    try:
        payload = decode_signed_json(package_text, settings.update_public_key_hex, UPDATE_PREFIX)
    except SignatureError as exc:
        raise InvalidInputError(
            "Update package is not valid or its signature does not match."
        ) from exc
    try:
        parsed = UpdatePayload.model_validate(payload)
    except ValidationError as exc:
        raise InvalidInputError("Update package is missing required fields.") from exc
    return UpdateInfo(
        version=parsed.version,
        released_at=parsed.released_at,
        notes=parsed.notes,
        sha256=parsed.sha256,
        url=parsed.url,
        current_version=settings.app_version,
        is_newer=is_newer_version(parsed.version, settings.app_version),
    )
