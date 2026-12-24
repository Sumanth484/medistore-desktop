"""Read models for events, audit history and the admin overview."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.common.clock import to_utc, utc_now
from app.db.models import (
    DEVICE_STATUS_ACTIVE,
    DEVICE_STATUS_PENDING,
    LICENCE_STATUS_ACTIVE,
    ActivationKey,
    AdminAuditLog,
    Customer,
    Device,
    Licence,
    LicenceEvent,
)


def list_events(
    session: Session,
    *,
    licence_id: str | None = None,
    event_type: str | None = None,
    search: str | None = None,
    limit: int = 200,
) -> list[LicenceEvent]:
    statement = select(LicenceEvent).order_by(LicenceEvent.created_at.desc()).limit(limit)
    if licence_id:
        statement = statement.where(LicenceEvent.licence_id == licence_id)
    if event_type:
        statement = statement.where(LicenceEvent.event_type == event_type)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        device_ids = select(Device.id).where(Device.device_id.ilike(pattern))
        statement = statement.where(
            LicenceEvent.event_type.ilike(pattern) | LicenceEvent.device_id.in_(device_ids)
        )
    return list(session.scalars(statement).all())


def list_audit(
    session: Session,
    *,
    action: str | None = None,
    search: str | None = None,
    limit: int = 200,
) -> list[AdminAuditLog]:
    statement = select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(limit)
    if action:
        statement = statement.where(AdminAuditLog.action == action)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            AdminAuditLog.action.ilike(pattern)
            | AdminAuditLog.admin_username.ilike(pattern)
            | AdminAuditLog.summary.ilike(pattern)
        )
    return list(session.scalars(statement).all())


def _count(session: Session, statement: Any) -> int:
    return int(session.scalar(statement) or 0)


def overview(session: Session, *, now: datetime | None = None) -> dict[str, Any]:
    current = now or utc_now()
    soon = current + timedelta(days=30)
    licences = session.scalars(select(Licence).options()).all()
    near_limit: list[dict[str, object]] = []
    for licence in licences:
        active_count = int(
            session.scalar(
                select(func.count())
                .select_from(Device)
                .where(
                    Device.licence_id == licence.id, Device.status == DEVICE_STATUS_ACTIVE
                )
            )
            or 0
        )
        if licence.status == LICENCE_STATUS_ACTIVE and active_count >= licence.max_devices:
            near_limit.append(
                {
                    "licence_id": str(licence.id),
                    "customer_name": licence.customer.name,
                    "active_devices": active_count,
                    "max_devices": licence.max_devices,
                    "expires_at": to_utc(licence.expires_at).isoformat(),
                }
            )
    expiring = session.scalars(
        select(Licence)
        .where(
            Licence.status == LICENCE_STATUS_ACTIVE,
            Licence.expires_at >= current,
            Licence.expires_at <= soon,
        )
        .order_by(Licence.expires_at)
    ).all()
    expired = session.scalars(
        select(Licence)
        .where(Licence.status == LICENCE_STATUS_ACTIVE, Licence.expires_at < current)
        .order_by(Licence.expires_at)
    ).all()
    pending = session.scalars(
        select(Device)
        .where(Device.status == DEVICE_STATUS_PENDING)
        .order_by(Device.first_seen_at)
    ).all()

    def _licence_row(item: Licence) -> dict[str, object]:
        return {
            "licence_id": str(item.id),
            "customer_name": item.customer.name,
            "status": item.status,
            "expires_at": to_utc(item.expires_at).isoformat(),
            "max_devices": item.max_devices,
        }

    return {
        "generated_at": current.isoformat(),
        "counts": {
            "customers": _count(session, select(func.count()).select_from(Customer)),
            "licences": len(licences),
            "active_licences": sum(
                1
                for item in licences
                if item.status == LICENCE_STATUS_ACTIVE and to_utc(item.expires_at) >= current
            ),
            "suspended_licences": sum(1 for item in licences if item.status == "suspended"),
            "revoked_licences": sum(1 for item in licences if item.status == "revoked"),
            "active_devices": _count(
                session,
                select(func.count())
                .select_from(Device)
                .where(Device.status == DEVICE_STATUS_ACTIVE),
            ),
            "pending_requests": _count(
                session,
                select(func.count())
                .select_from(Device)
                .where(Device.status == DEVICE_STATUS_PENDING),
            ),
        },
        "expiring_in_30_days": [_licence_row(item) for item in expiring],
        "expired": [_licence_row(item) for item in expired],
        "pending_requests": [
            {
                "device_row_id": str(item.id),
                "device_id": item.device_id,
                "display_name": item.display_name,
                "licence_id": str(item.licence_id),
                "customer_name": item.licence.customer.name,
                "first_seen_at": to_utc(item.first_seen_at).isoformat(),
            }
            for item in pending
        ],
        "near_limit": near_limit,
    }


def licence_key_hint(session: Session, licence_id: Any) -> str | None:
    return session.scalar(
        select(ActivationKey.key_hint).where(
            ActivationKey.licence_id == licence_id, ActivationKey.revoked_at.is_(None)
        )
    )
