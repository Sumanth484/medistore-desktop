"""Desktop licence and device certificate validation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, ValidationError

from app.common.signing import SignatureError, decode_signed_json
from app.config import Settings


class LicenceCertificatePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    version: int
    kid: str
    licence_id: str
    customer_id: str
    customer_name: str
    status: str
    issued_at: datetime
    expires_at: datetime
    max_devices: int
    offline_grace_days: int


class DeviceCertificatePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    version: int
    kid: str
    licence_id: str
    device_id: str
    fingerprint_hash: str
    public_key: str
    issued_at: datetime
    not_after: datetime
    status: str


@dataclass(frozen=True)
class VerifiedCertificates:
    licence: LicenceCertificatePayload
    device: DeviceCertificatePayload


class CertificateError(RuntimeError):
    pass


def parse_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def verify_certificates(
    licence_token: str,
    device_token: str,
    *,
    settings: Settings,
    device_id: str,
    fingerprint_hash: str,
) -> VerifiedCertificates:
    try:
        licence_raw = decode_signed_json(
            licence_token,
            settings.licensing_public_key_hex,
            "MDL2",
        )
        device_raw = decode_signed_json(
            device_token,
            settings.licensing_public_key_hex,
            "MDD1",
        )
        licence = LicenceCertificatePayload.model_validate(licence_raw)
        device = DeviceCertificatePayload.model_validate(device_raw)
    except (SignatureError, ValidationError, ValueError) as exc:
        raise CertificateError("Licensing certificate is invalid or tampered.") from exc

    if licence.version != 2 or device.version != 1:
        raise CertificateError("Licensing certificate version is not supported.")
    if licence.kid != device.kid:
        raise CertificateError("Licensing certificates use mismatched signing keys.")
    if licence.licence_id != device.licence_id:
        raise CertificateError("Licence and device certificates do not belong together.")
    if device.device_id != device_id:
        raise CertificateError("Device certificate belongs to a different device.")
    if device.fingerprint_hash != fingerprint_hash:
        raise CertificateError("Device certificate does not match this computer.")
    if licence.status not in {"active", "suspended", "revoked", "expired"}:
        raise CertificateError("Licence certificate contains an unknown status.")
    if device.status not in {"active", "deactivated", "replaced", "rejected"}:
        raise CertificateError("Device certificate contains an unknown status.")
    return VerifiedCertificates(licence=licence, device=device)
