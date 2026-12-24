"""Device activation, revalidation, limits, replacement and admin device actions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.common.clock import utc_now
from app.common.signing import (
    license_request_message,
    normalize_public_key,
    parse_utc,
    revalidate_message,
    verify_ed25519,
)
from app.config import Settings
from app.db.models import (
    DEVICE_STATUS_ACTIVE,
    DEVICE_STATUS_DEACTIVATED,
    DEVICE_STATUS_PENDING,
    DEVICE_STATUS_REJECTED,
    DEVICE_STATUS_REPLACED,
    EVENT_ACTIVATED,
    EVENT_DEACTIVATED,
    EVENT_REACTIVATED,
    EVENT_REPLACED,
    EVENT_REPLACEMENT_REQUESTED,
    EVENT_REVALIDATED,
    EVENT_VALIDATION_FAILED,
    LICENCE_STATUS_ACTIVE,
    LICENCE_STATUS_REVOKED,
    LICENCE_STATUS_SUSPENDED,
    ActivationKey,
    Device,
    Licence,
)
from app.domain.admin_auth import AdminContext
from app.domain.audit import record_audit, record_event
from app.domain.certificates import (
    effective_licence_status,
    issue_certificates,
)
from app.domain.errors import (
    AuthError,
    ConflictError,
    InvalidInputError,
    NotFoundError,
    PermissionDeniedError,
)
from app.domain.licences import hash_activation_key


@dataclass(frozen=True)
class ActivationInput:
    activation_key: str
    device_id: str
    fingerprint_hash: str
    public_key: str
    display_name: str
    os_version: str
    app_version: str
    request_timestamp: str
    request_signature: str

    def signed_payload(self) -> dict[str, object]:
        return {
            "activation_key": self.activation_key,
            "device_id": self.device_id,
            "fingerprint_hash": self.fingerprint_hash,
            "public_key": self.public_key,
            "display_name": self.display_name,
            "os_version": self.os_version,
            "app_version": self.app_version,
            "request_timestamp": self.request_timestamp,
        }


@dataclass(frozen=True)
class CertificateResponse:
    licence_id: str
    device_id: str
    status: str
    licence_certificate: str
    device_certificate: str


@dataclass(frozen=True)
class RevalidationResponse:
    licence_id: str
    device_id: str
    status: str
    device_status: str
    licence_certificate: str
    device_certificate: str


def _check_timestamp(timestamp: str, now: datetime, settings: Settings) -> datetime:
    parsed = parse_utc(timestamp)
    if parsed is None:
        raise AuthError("Request timestamp is not valid.", code="invalid_timestamp")
    skew = abs((now - parsed).total_seconds())
    if skew > settings.request_timeout_seconds:
        raise AuthError("Request timestamp is outside the allowed window.", code="stale_request")
    return parsed


def _active_count(session: Session, licence_id: uuid.UUID) -> int:
    count = session.scalar(
        select(func.count())
        .select_from(Device)
        .where(Device.licence_id == licence_id, Device.status == DEVICE_STATUS_ACTIVE)
    )
    return int(count or 0)


def _audit_device(device: Device) -> dict[str, Any]:
    return {
        "device_id": device.device_id,
        "licence_id": str(device.licence_id),
        "fingerprint_hash": device.fingerprint_hash,
        "display_name": device.display_name,
        "status": device.status,
    }


def _pending_response(device: Device, licence: Licence) -> ConflictError:
    return ConflictError(
        "This licence has reached its device limit. Contact the administrator to approve "
        "this computer.",
        code="device_limit_reached",
        request_id=str(device.id),
        max_devices=licence.max_devices,
    )


def activate_device(
    session: Session,
    settings: Settings,
    payload: ActivationInput,
    *,
    now: datetime | None = None,
) -> CertificateResponse:
    """Register one desktop device against an activation key and issue certificates."""
    current = now or utc_now()
    public_key = normalize_public_key(payload.public_key)
    if public_key is None:
        raise AuthError("The device public key is not valid.", code="invalid_public_key")
    _check_timestamp(payload.request_timestamp, current, settings)
    message = license_request_message(payload.signed_payload())
    if not verify_ed25519(public_key, payload.request_signature, message):
        raise AuthError("The request signature is not valid.", code="invalid_signature")

    pending_error: ConflictError | None = None
    result: CertificateResponse | None = None
    with session.begin():
        key_hash = hash_activation_key(payload.activation_key)
        key = session.scalar(
            select(ActivationKey).where(
                ActivationKey.key_hash == key_hash, ActivationKey.revoked_at.is_(None)
            )
        )
        if key is None:
            raise AuthError("The activation key is not valid.", code="invalid_activation_key")
        licence = session.scalar(
            select(Licence).where(Licence.id == key.licence_id).with_for_update()
        )
        if licence is None:
            raise AuthError("The activation key is not valid.", code="invalid_activation_key")
        if licence.status == LICENCE_STATUS_SUSPENDED:
            raise PermissionDeniedError("This licence is suspended.", code="licence_suspended")
        if licence.status == LICENCE_STATUS_REVOKED:
            raise PermissionDeniedError("This licence is revoked.", code="licence_revoked")
        if licence.status != LICENCE_STATUS_ACTIVE:
            raise PermissionDeniedError("This licence is not active.", code="licence_inactive")
        if effective_licence_status(licence, current) == "expired":
            raise PermissionDeniedError("This licence has expired.", code="licence_expired")

        same_device = session.scalar(select(Device).where(Device.device_id == payload.device_id))
        if same_device is not None:
            if same_device.licence_id != licence.id:
                raise ConflictError(
                    "This device is registered to another licence.",
                    code="device_registered_elsewhere",
                )
            if same_device.fingerprint_hash != payload.fingerprint_hash:
                raise ConflictError(
                    "This device ID was registered on a different machine. "
                    "Contact the administrator.",
                    code="device_changed",
                )
            if same_device.status == DEVICE_STATUS_PENDING:
                pending_error = _pending_response(same_device, licence)
            elif same_device.status in (DEVICE_STATUS_DEACTIVATED, DEVICE_STATUS_REPLACED):
                raise PermissionDeniedError(
                    "This device is deactivated. Contact the administrator.",
                    code="device_deactivated",
                )
            elif same_device.status == DEVICE_STATUS_REJECTED:
                raise PermissionDeniedError(
                    "This device request was rejected. Contact the administrator.",
                    code="device_rejected",
                )
            else:
                same_device.public_key = public_key
                same_device.display_name = payload.display_name
                same_device.os_version = payload.os_version
                same_device.app_version = payload.app_version
                same_device.last_seen_at = current
                same_device.last_validation_at = current
                same_device.updated_at = current
                session.flush()
                record_event(
                    session,
                    licence_id=licence.id,
                    device_id=same_device.id,
                    event_type=EVENT_REACTIVATED,
                    now=current,
                )
                pair = issue_certificates(licence, same_device, now=current, settings=settings)
                result = CertificateResponse(
                    licence_id=str(licence.id),
                    device_id=same_device.device_id,
                    status=DEVICE_STATUS_ACTIVE,
                    licence_certificate=pair.licence_certificate,
                    device_certificate=pair.device_certificate,
                )
        if result is None and pending_error is None:
            duplicate = session.scalar(
                select(Device).where(
                    Device.licence_id == licence.id,
                    Device.fingerprint_hash == payload.fingerprint_hash,
                    Device.status.in_((DEVICE_STATUS_PENDING, DEVICE_STATUS_ACTIVE)),
                )
            )
            if duplicate is not None:
                raise ConflictError(
                    "This computer is already registered to this licence. "
                    "Contact the administrator to replace a device.",
                    code="duplicate_fingerprint",
                )
            device = Device(
                licence_id=licence.id,
                device_id=payload.device_id,
                fingerprint_hash=payload.fingerprint_hash,
                public_key=public_key,
                display_name=payload.display_name,
                os_version=payload.os_version,
                app_version=payload.app_version,
                status=DEVICE_STATUS_ACTIVE,
                first_seen_at=current,
                last_seen_at=current,
                last_validation_at=current,
                created_at=current,
                updated_at=current,
            )
            if _active_count(session, licence.id) >= licence.max_devices:
                device.status = DEVICE_STATUS_PENDING
                session.add(device)
                session.flush()
                record_event(
                    session,
                    licence_id=licence.id,
                    device_id=device.id,
                    event_type=EVENT_REPLACEMENT_REQUESTED,
                    detail={"reason": "device_limit_reached"},
                    now=current,
                )
                pending_error = _pending_response(device, licence)
            else:
                session.add(device)
                session.flush()
                record_event(
                    session,
                    licence_id=licence.id,
                    device_id=device.id,
                    event_type=EVENT_ACTIVATED,
                    now=current,
                )
                pair = issue_certificates(licence, device, now=current, settings=settings)
                result = CertificateResponse(
                    licence_id=str(licence.id),
                    device_id=device.device_id,
                    status=DEVICE_STATUS_ACTIVE,
                    licence_certificate=pair.licence_certificate,
                    device_certificate=pair.device_certificate,
                )
    if pending_error is not None:
        raise pending_error
    if result is None:
        raise RuntimeError("Activation did not finish.")
    return result


def revalidate_device(
    session: Session,
    settings: Settings,
    *,
    device_id: str,
    timestamp: str,
    signature: str,
    body: bytes,
    method: str = "POST",
    path: str = "/api/v1/devices/revalidate",
    now: datetime | None = None,
) -> RevalidationResponse:
    """Validate a registered device by its request signature and return fresh certificates."""
    current = now or utc_now()
    _check_timestamp(timestamp, current, settings)
    result: RevalidationResponse | None = None
    with session.begin():
        device = session.scalar(select(Device).where(Device.device_id == device_id))
        if device is None:
            raise AuthError("Unknown device.", code="invalid_device")
        message = revalidate_message(method, path, timestamp, body)
        if not verify_ed25519(device.public_key, signature, message):
            raise AuthError("The request signature is not valid.", code="invalid_signature")
        device.last_seen_at = current
        device.updated_at = current
        if device.status == DEVICE_STATUS_PENDING:
            raise PermissionDeniedError(
                "This device is waiting for approval.",
                code="device_pending",
            )
        if device.status == DEVICE_STATUS_REJECTED:
            raise PermissionDeniedError(
                "This device request was rejected.", code="device_rejected"
            )
        licence = device.licence
        if device.status in (DEVICE_STATUS_DEACTIVATED, DEVICE_STATUS_REPLACED):
            record_event(
                session,
                licence_id=licence.id,
                device_id=device.id,
                event_type=EVENT_VALIDATION_FAILED,
                detail={"reason": "device_deactivated"},
                now=current,
            )
            pair = issue_certificates(
                licence, device, now=current, settings=settings, device_status="deactivated"
            )
            result = RevalidationResponse(
                licence_id=str(licence.id),
                device_id=device.device_id,
                status="deactivated",
                device_status="deactivated",
                licence_certificate=pair.licence_certificate,
                device_certificate=pair.device_certificate,
            )
        else:
            device.last_validation_at = current
            licence_status = effective_licence_status(licence, current)
            if licence_status != LICENCE_STATUS_ACTIVE:
                record_event(
                    session,
                    licence_id=licence.id,
                    device_id=device.id,
                    event_type=EVENT_VALIDATION_FAILED,
                    detail={"reason": licence_status},
                    now=current,
                )
            else:
                record_event(
                    session,
                    licence_id=licence.id,
                    device_id=device.id,
                    event_type=EVENT_REVALIDATED,
                    now=current,
                )
            pair = issue_certificates(licence, device, now=current, settings=settings)
            result = RevalidationResponse(
                licence_id=str(licence.id),
                device_id=device.device_id,
                status=licence_status,
                device_status=device.status,
                licence_certificate=pair.licence_certificate,
                device_certificate=pair.device_certificate,
            )
    if result is None:
        raise RuntimeError("Revalidation did not finish.")
    return result


def get_device(session: Session, row_id: uuid.UUID) -> Device:
    device = session.get(Device, row_id)
    if device is None:
        raise NotFoundError("Device not found.")
    return device


def list_devices(
    session: Session,
    *,
    licence_id: uuid.UUID | None = None,
    status: str | None = None,
) -> list[Device]:
    statement = select(Device).order_by(Device.last_seen_at.desc())
    if licence_id is not None:
        statement = statement.where(Device.licence_id == licence_id)
    if status is not None:
        statement = statement.where(Device.status == status)
    return list(session.scalars(statement).all())


def pending_devices(session: Session, *, licence_id: uuid.UUID | None = None) -> list[Device]:
    return list_devices(session, licence_id=licence_id, status=DEVICE_STATUS_PENDING)


def deactivate_device(
    session: Session,
    *,
    admin: AdminContext,
    device_row_id: uuid.UUID,
    now: datetime | None = None,
) -> Device:
    current = now or utc_now()
    device = get_device(session, device_row_id)
    if device.status not in (DEVICE_STATUS_ACTIVE, DEVICE_STATUS_PENDING):
        raise InvalidInputError("Only an active or pending device can be deactivated.")
    before = _audit_device(device)
    device.status = DEVICE_STATUS_DEACTIVATED
    device.deactivated_at = current
    device.updated_at = current
    record_event(
        session,
        licence_id=device.licence_id,
        device_id=device.id,
        event_type=EVENT_DEACTIVATED,
        now=current,
    )
    record_audit(
        session,
        admin_id=admin.admin_id,
        admin_username=admin.username,
        action="device.deactivated",
        target_type="device",
        target_id=str(device.id),
        summary=f"Deactivated device {device.display_name}",
        before=before,
        after=_audit_device(device),
        now=current,
    )
    session.commit()
    return device


def reactivate_device(
    session: Session,
    *,
    admin: AdminContext,
    device_row_id: uuid.UUID,
    now: datetime | None = None,
) -> Device:
    current = now or utc_now()
    error: ConflictError | None = None
    device: Device | None = None
    with session.begin():
        licence_id = session.scalar(
            select(Device.licence_id).where(Device.id == device_row_id)
        )
        if licence_id is None:
            raise NotFoundError("Device not found.")
        session.execute(select(Licence).where(Licence.id == licence_id).with_for_update())
        device = get_device(session, device_row_id)
        if device.status != DEVICE_STATUS_DEACTIVATED:
            raise InvalidInputError("Only a deactivated device can be reactivated.")
        if _active_count(session, licence_id) >= device.licence.max_devices:
            error = ConflictError(
                "This licence has reached its device limit. Deactivate another device first.",
                code="device_limit_reached",
            )
        else:
            before = _audit_device(device)
            device.status = DEVICE_STATUS_ACTIVE
            device.deactivated_at = None
            device.updated_at = current
            record_event(
                session,
                licence_id=device.licence_id,
                device_id=device.id,
                event_type=EVENT_REACTIVATED,
                now=current,
            )
            record_audit(
                session,
                admin_id=admin.admin_id,
                admin_username=admin.username,
                action="device.reactivated",
                target_type="device",
                target_id=str(device.id),
                summary=f"Reactivated device {device.display_name}",
                before=before,
                after=_audit_device(device),
                now=current,
            )
    if error is not None:
        raise error
    if device is None:
        raise RuntimeError("Reactivation did not finish.")
    return device


def approve_replacement(
    session: Session,
    *,
    admin: AdminContext,
    device_row_id: uuid.UUID,
    replace_device_id: uuid.UUID,
    now: datetime | None = None,
) -> Device:
    """Mark the old device replaced and the pending device active in one transaction."""
    current = now or utc_now()
    error: ConflictError | None = None
    result: Device | None = None
    with session.begin():
        licence_id = session.scalar(
            select(Device.licence_id).where(Device.id == device_row_id)
        )
        if licence_id is None:
            raise NotFoundError("Device request not found.")
        session.execute(select(Licence).where(Licence.id == licence_id).with_for_update())
        pending = get_device(session, device_row_id)
        old = session.get(Device, replace_device_id)
        if old is None:
            raise NotFoundError("Device to replace not found.")
        if pending.status != DEVICE_STATUS_PENDING:
            raise InvalidInputError("This device is not a pending request.")
        if old.licence_id != pending.licence_id:
            raise InvalidInputError("Both devices must belong to the same licence.")
        if old.id == pending.id:
            raise InvalidInputError("A device cannot replace itself.")
        if old.status != DEVICE_STATUS_ACTIVE:
            error = ConflictError(
                "The device to replace is not active. Refresh and try again.",
                code="device_not_active",
            )
        else:
            old_before = _audit_device(old)
            pending_before = _audit_device(pending)
            old.status = DEVICE_STATUS_REPLACED
            old.replaced_by_device_id = pending.id
            old.deactivated_at = current
            old.updated_at = current
            pending.status = DEVICE_STATUS_ACTIVE
            pending.deactivated_at = None
            pending.last_validation_at = current
            pending.updated_at = current
            record_event(
                session,
                licence_id=pending.licence_id,
                device_id=old.id,
                event_type=EVENT_REPLACED,
                detail={"replaced_by": pending.device_id},
                now=current,
            )
            record_event(
                session,
                licence_id=pending.licence_id,
                device_id=pending.id,
                event_type=EVENT_ACTIVATED,
                detail={"replaced_device": old.device_id},
                now=current,
            )
            record_audit(
                session,
                admin_id=admin.admin_id,
                admin_username=admin.username,
                action="device.replacement_approved",
                target_type="device",
                target_id=str(pending.id),
                summary=f"Approved {pending.display_name} to replace {old.display_name}",
                before={"old": old_before, "pending": pending_before},
                after={"old": _audit_device(old), "pending": _audit_device(pending)},
                now=current,
            )
            result = pending
    if error is not None:
        raise error
    if result is None:
        raise RuntimeError("Replacement did not finish.")
    return result


def reject_device(
    session: Session,
    *,
    admin: AdminContext,
    device_row_id: uuid.UUID,
    now: datetime | None = None,
) -> Device:
    current = now or utc_now()
    device = get_device(session, device_row_id)
    if device.status != DEVICE_STATUS_PENDING:
        raise InvalidInputError("Only a pending device request can be rejected.")
    before = _audit_device(device)
    device.status = DEVICE_STATUS_REJECTED
    device.updated_at = current
    record_event(
        session,
        licence_id=device.licence_id,
        device_id=device.id,
        event_type=EVENT_VALIDATION_FAILED,
        detail={"reason": "rejected_by_admin"},
        now=current,
    )
    record_audit(
        session,
        admin_id=admin.admin_id,
        admin_username=admin.username,
        action="device.rejected",
        target_type="device",
        target_id=str(device.id),
        summary=f"Rejected device request {device.display_name}",
        before=before,
        after=_audit_device(device),
        now=current,
    )
    session.commit()
    return device
