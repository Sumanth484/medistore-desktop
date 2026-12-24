"""Signed licence and device certificates (MDL2 and MDD1)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.common.clock import to_utc
from app.common.signing import (
    DEVICE_PREFIX,
    LICENCE_PREFIX,
    encode_signed_json,
    utc_iso,
)
from app.config import Settings
from app.db.models import (
    LICENCE_STATUS_ACTIVE,
    LICENCE_STATUS_SUSPENDED,
    Device,
    Licence,
)

LICENCE_CERT_VERSION = 2
DEVICE_CERT_VERSION = 1


@dataclass(frozen=True)
class CertificatePair:
    licence_certificate: str
    device_certificate: str


def effective_licence_status(licence: Licence, now: datetime) -> str:
    """Return active, expired, suspended or revoked for signing and API output."""
    if licence.status == LICENCE_STATUS_SUSPENDED:
        return LICENCE_STATUS_SUSPENDED
    if licence.status != LICENCE_STATUS_ACTIVE:
        return licence.status
    if to_utc(licence.expires_at) < now:
        return "expired"
    return LICENCE_STATUS_ACTIVE


def device_not_after(licence: Licence) -> datetime:
    return to_utc(licence.expires_at) + timedelta(days=licence.offline_grace_days)


def _private_key(settings: Settings) -> str:
    from app.common.signing import load_private_key_hex

    return load_private_key_hex(settings.signing_key_file, settings.signing_key_hex)


def build_licence_payload(
    licence: Licence,
    *,
    now: datetime,
    settings: Settings,
) -> dict[str, object]:
    return {
        "version": LICENCE_CERT_VERSION,
        "kid": settings.signing_kid,
        "licence_id": str(licence.id),
        "customer_id": str(licence.customer_id),
        "customer_name": licence.customer.name,
        "status": effective_licence_status(licence, now),
        "issued_at": utc_iso(now),
        "expires_at": utc_iso(to_utc(licence.expires_at)),
        "max_devices": licence.max_devices,
        "offline_grace_days": licence.offline_grace_days,
    }


def build_device_payload(
    device: Device,
    licence: Licence,
    *,
    now: datetime,
    settings: Settings,
    status: str | None = None,
) -> dict[str, object]:
    return {
        "version": DEVICE_CERT_VERSION,
        "kid": settings.signing_kid,
        "licence_id": str(licence.id),
        "device_id": device.device_id,
        "fingerprint_hash": device.fingerprint_hash,
        "public_key": device.public_key,
        "issued_at": utc_iso(now),
        "not_after": utc_iso(device_not_after(licence)),
        "status": status or device.status,
    }


def issue_certificates(
    licence: Licence,
    device: Device,
    *,
    now: datetime,
    settings: Settings,
    device_status: str | None = None,
) -> CertificatePair:
    """Sign a fresh licence certificate and device certificate."""
    private_key = _private_key(settings)
    licence_payload = build_licence_payload(licence, now=now, settings=settings)
    device_payload = build_device_payload(
        device, licence, now=now, settings=settings, status=device_status
    )
    return CertificatePair(
        licence_certificate=encode_signed_json(licence_payload, private_key, LICENCE_PREFIX),
        device_certificate=encode_signed_json(device_payload, private_key, DEVICE_PREFIX),
    )


def licence_snapshot(licence: Licence) -> dict[str, object]:
    return {
        "id": str(licence.id),
        "customer_id": str(licence.customer_id),
        "status": licence.status,
        "expires_at": utc_iso(to_utc(licence.expires_at)),
        "max_devices": licence.max_devices,
        "offline_grace_days": licence.offline_grace_days,
        "notes": licence.notes,
    }


def new_licence_id() -> uuid.UUID:
    return uuid.uuid4()
