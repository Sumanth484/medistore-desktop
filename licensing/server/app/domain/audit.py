"""Append-only admin audit log and licence event helpers."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.common.clock import utc_now
from app.db.models import AdminAuditLog, LicenceEvent


def record_audit(
    session: Session,
    *,
    admin_id: uuid.UUID | None,
    admin_username: str,
    action: str,
    target_type: str,
    target_id: str | None = None,
    summary: str = "",
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> AdminAuditLog:
    """Append one admin audit row. The caller owns the transaction."""
    entry = AdminAuditLog(
        admin_id=admin_id,
        admin_username=admin_username,
        action=action,
        target_type=target_type,
        target_id=target_id,
        summary=summary,
        before=before,
        after=after,
        created_at=now or utc_now(),
    )
    session.add(entry)
    session.flush()
    return entry


def record_event(
    session: Session,
    *,
    licence_id: uuid.UUID,
    event_type: str,
    device_id: uuid.UUID | None = None,
    detail: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> LicenceEvent:
    """Append one licence history row. The caller owns the transaction."""
    event = LicenceEvent(
        licence_id=licence_id,
        device_id=device_id,
        event_type=event_type,
        detail=detail,
        created_at=now or utc_now(),
    )
    session.add(event)
    session.flush()
    return event
