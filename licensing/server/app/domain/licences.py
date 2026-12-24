"""Licences, activation keys and their admin actions."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.common.clock import to_utc, utc_now
from app.db.models import (
    EVENT_KEY_ROTATED,
    EVENT_REACTIVATED_LICENCE,
    EVENT_RENEWED,
    EVENT_REVOKED,
    EVENT_SUSPENDED,
    LICENCE_STATUS_ACTIVE,
    LICENCE_STATUS_REVOKED,
    LICENCE_STATUS_SUSPENDED,
    ActivationKey,
    Customer,
    Device,
    Licence,
)
from app.domain.admin_auth import AdminContext
from app.domain.audit import record_audit, record_event
from app.domain.certificates import licence_snapshot
from app.domain.errors import InvalidInputError, NotFoundError

KEY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
KEY_CHARS = 32  # 160 bits of entropy
KEY_PREFIX = "MDK"


@dataclass(frozen=True)
class CreatedLicence:
    licence: Licence
    activation_key: str


def normalize_activation_key(value: str) -> str:
    return "".join(char for char in value.upper() if char.isalnum())


def hash_activation_key(value: str) -> str:
    return hashlib.sha256(normalize_activation_key(value).encode("ascii")).hexdigest()


def generate_activation_key() -> str:
    chars = "".join(secrets.choice(KEY_ALPHABET) for _ in range(KEY_CHARS))
    groups = "-".join(chars[index : index + 4] for index in range(0, KEY_CHARS, 4))
    return f"{KEY_PREFIX}-{groups}"


def key_hint(clear_key: str) -> str:
    return normalize_activation_key(clear_key)[-4:]


def _validate_max_devices(value: int) -> int:
    if value < 1 or value > 100:
        raise InvalidInputError("max_devices must be between 1 and 100.")
    return value


def _validate_grace_days(value: int) -> int:
    if value < 0 or value > 90:
        raise InvalidInputError("offline_grace_days must be between 0 and 90.")
    return value


def _validate_expiry(value: datetime, now: datetime) -> datetime:
    expires = to_utc(value)
    if expires <= now:
        raise InvalidInputError("expires_at must be in the future.")
    return expires



def get_licence(session: Session, licence_id: uuid.UUID) -> Licence:
    licence = session.scalar(
        select(Licence).options(selectinload(Licence.customer)).where(Licence.id == licence_id)
    )
    if licence is None:
        raise NotFoundError("Licence not found.")
    return licence


def active_key_for(session: Session, licence_id: uuid.UUID) -> ActivationKey | None:
    return session.scalar(
        select(ActivationKey).where(
            ActivationKey.licence_id == licence_id, ActivationKey.revoked_at.is_(None)
        )
    )


def list_licences(
    session: Session,
    *,
    customer_id: uuid.UUID | None = None,
    status: str | None = None,
    search: str | None = None,
    now: datetime | None = None,
) -> list[tuple[Licence, int, int]]:
    """Return (licence, active device count, pending device count)."""
    current = now or utc_now()
    active_counts = (
        select(Device.licence_id, func.count(Device.id).label("active_count"))
        .where(Device.status == "active")
        .group_by(Device.licence_id)
        .subquery()
    )
    pending_counts = (
        select(Device.licence_id, func.count(Device.id).label("pending_count"))
        .where(Device.status == "pending")
        .group_by(Device.licence_id)
        .subquery()
    )
    statement = (
        select(
            Licence,
            func.coalesce(active_counts.c.active_count, 0),
            func.coalesce(pending_counts.c.pending_count, 0),
        )
        .join(Customer, Licence.customer_id == Customer.id)
        .outerjoin(active_counts, active_counts.c.licence_id == Licence.id)
        .outerjoin(pending_counts, pending_counts.c.licence_id == Licence.id)
        .options(selectinload(Licence.customer))
        .order_by(Licence.created_at.desc())
    )
    if customer_id is not None:
        statement = statement.where(Licence.customer_id == customer_id)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            Customer.name.ilike(pattern) | Licence.id.cast(str).ilike(pattern)
        )
    if status == "expired":
        statement = statement.where(
            Licence.status == LICENCE_STATUS_ACTIVE, Licence.expires_at < current
        )
    elif status is not None:
        statement = statement.where(Licence.status == status)
    rows = session.execute(statement).all()
    return [(row[0], int(row[1]), int(row[2])) for row in rows]


def create_licence(
    session: Session,
    *,
    admin: AdminContext,
    customer_id: uuid.UUID,
    expires_at: datetime,
    max_devices: int = 5,
    offline_grace_days: int = 7,
    notes: str | None = None,
    now: datetime | None = None,
) -> CreatedLicence:
    current = now or utc_now()
    customer = session.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found.")
    if not customer.is_active:
        raise InvalidInputError("Customer is disabled. Enable it before creating a licence.")
    licence = Licence(
        customer_id=customer.id,
        status=LICENCE_STATUS_ACTIVE,
        issued_at=current,
        expires_at=_validate_expiry(expires_at, current),
        max_devices=_validate_max_devices(max_devices),
        offline_grace_days=_validate_grace_days(offline_grace_days),
        notes=notes.strip() if notes and notes.strip() else None,
        created_at=current,
        updated_at=current,
    )
    session.add(licence)
    session.flush()
    clear_key = generate_activation_key()
    key = ActivationKey(
        licence_id=licence.id,
        key_hash=hash_activation_key(clear_key),
        key_hint=key_hint(clear_key),
        created_at=current,
        created_by=admin.admin_id,
    )
    session.add(key)
    session.flush()
    record_audit(
        session,
        admin_id=admin.admin_id,
        admin_username=admin.username,
        action="licence.created",
        target_type="licence",
        target_id=str(licence.id),
        summary=f"Created licence for {customer.name}",
        after={**licence_snapshot(licence), "key_hint": key.key_hint},
        now=current,
    )
    session.commit()
    return CreatedLicence(licence=get_licence(session, licence.id), activation_key=clear_key)


def update_licence(
    session: Session,
    *,
    admin: AdminContext,
    licence_id: uuid.UUID,
    changes: dict[str, Any],
    now: datetime | None = None,
) -> Licence:
    current = now or utc_now()
    licence = get_licence(session, licence_id)
    before = licence_snapshot(licence)
    if "expires_at" in changes:
        licence.expires_at = _validate_expiry(changes["expires_at"], current)
    if "max_devices" in changes:
        licence.max_devices = _validate_max_devices(int(changes["max_devices"]))
    if "offline_grace_days" in changes:
        licence.offline_grace_days = _validate_grace_days(int(changes["offline_grace_days"]))
    if "notes" in changes:
        value = changes["notes"]
        licence.notes = str(value).strip() if value and str(value).strip() else None
    licence.updated_at = current
    record_audit(
        session,
        admin_id=admin.admin_id,
        admin_username=admin.username,
        action="licence.updated",
        target_type="licence",
        target_id=str(licence.id),
        summary="Updated licence",
        before=before,
        after=licence_snapshot(licence),
        now=current,
    )
    session.commit()
    return licence


def renew_licence(
    session: Session,
    *,
    admin: AdminContext,
    licence_id: uuid.UUID,
    days: int,
    now: datetime | None = None,
) -> Licence:
    current = now or utc_now()
    if days < 1 or days > 3650:
        raise InvalidInputError("days must be between 1 and 3650.")
    licence = get_licence(session, licence_id)
    before = licence_snapshot(licence)
    base = max(current, to_utc(licence.expires_at))
    licence.expires_at = base + timedelta(days=days)
    licence.updated_at = current
    record_event(
        session,
        licence_id=licence.id,
        event_type=EVENT_RENEWED,
        detail={"days": days, "expires_at": licence.expires_at.isoformat()},
        now=current,
    )
    record_audit(
        session,
        admin_id=admin.admin_id,
        admin_username=admin.username,
        action="licence.renewed",
        target_type="licence",
        target_id=str(licence.id),
        summary=f"Renewed licence by {days} days",
        before=before,
        after=licence_snapshot(licence),
        now=current,
    )
    session.commit()
    return licence


def _set_status(
    session: Session,
    *,
    admin: AdminContext,
    licence_id: uuid.UUID,
    status: str,
    action: str,
    event_type: str,
    now: datetime | None,
) -> Licence:
    current = now or utc_now()
    licence = get_licence(session, licence_id)
    before = licence_snapshot(licence)
    licence.status = status
    licence.updated_at = current
    record_event(session, licence_id=licence.id, event_type=event_type, now=current)
    record_audit(
        session,
        admin_id=admin.admin_id,
        admin_username=admin.username,
        action=action,
        target_type="licence",
        target_id=str(licence.id),
        summary=f"Licence {status}",
        before=before,
        after=licence_snapshot(licence),
        now=current,
    )
    session.commit()
    return licence


def suspend_licence(
    session: Session, *, admin: AdminContext, licence_id: uuid.UUID, now: datetime | None = None
) -> Licence:
    return _set_status(
        session,
        admin=admin,
        licence_id=licence_id,
        status=LICENCE_STATUS_SUSPENDED,
        action="licence.suspended",
        event_type=EVENT_SUSPENDED,
        now=now,
    )


def revive_licence(
    session: Session, *, admin: AdminContext, licence_id: uuid.UUID, now: datetime | None = None
) -> Licence:
    return _set_status(
        session,
        admin=admin,
        licence_id=licence_id,
        status=LICENCE_STATUS_ACTIVE,
        action="licence.reactivated",
        event_type=EVENT_REACTIVATED_LICENCE,
        now=now,
    )


def revoke_licence(
    session: Session, *, admin: AdminContext, licence_id: uuid.UUID, now: datetime | None = None
) -> Licence:
    return _set_status(
        session,
        admin=admin,
        licence_id=licence_id,
        status=LICENCE_STATUS_REVOKED,
        action="licence.revoked",
        event_type=EVENT_REVOKED,
        now=now,
    )


def set_limits(
    session: Session,
    *,
    admin: AdminContext,
    licence_id: uuid.UUID,
    max_devices: int | None = None,
    offline_grace_days: int | None = None,
    now: datetime | None = None,
) -> Licence:
    changes: dict[str, Any] = {}
    if max_devices is not None:
        changes["max_devices"] = _validate_max_devices(max_devices)
    if offline_grace_days is not None:
        changes["offline_grace_days"] = _validate_grace_days(offline_grace_days)
    return update_licence(
        session, admin=admin, licence_id=licence_id, changes=changes, now=now
    )


def rotate_key(
    session: Session, *, admin: AdminContext, licence_id: uuid.UUID, now: datetime | None = None
) -> CreatedLicence:
    """Revoke the current activation key and return a new clear key once."""
    current = now or utc_now()
    licence = get_licence(session, licence_id)
    existing = session.scalars(
        select(ActivationKey).where(
            ActivationKey.licence_id == licence.id, ActivationKey.revoked_at.is_(None)
        )
    ).all()
    for item in existing:
        item.revoked_at = current
        item.rotated_at = current
    session.flush()
    clear_key = generate_activation_key()
    key = ActivationKey(
        licence_id=licence.id,
        key_hash=hash_activation_key(clear_key),
        key_hint=key_hint(clear_key),
        created_at=current,
        created_by=admin.admin_id,
    )
    session.add(key)
    session.flush()
    record_event(
        session,
        licence_id=licence.id,
        event_type=EVENT_KEY_ROTATED,
        detail={"key_hint": key.key_hint},
        now=current,
    )
    record_audit(
        session,
        admin_id=admin.admin_id,
        admin_username=admin.username,
        action="licence.key_rotated",
        target_type="licence",
        target_id=str(licence.id),
        summary="Rotated activation key",
        after={"key_hint": key.key_hint},
        now=current,
    )
    session.commit()
    return CreatedLicence(licence=licence, activation_key=clear_key)
