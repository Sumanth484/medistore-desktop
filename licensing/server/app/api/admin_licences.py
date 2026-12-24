"""Admin licence endpoints: create, edit, renew, suspend, revoke, limits, key rotation."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Admin, DbSession
from app.api.schemas import (
    LicenceCreateRequest,
    LicencePatchRequest,
    LimitsRequest,
    RenewRequest,
)
from app.api.serializers import device_out, event_out, licence_out
from app.common.clock import utc_now
from app.db.models import Device, Licence
from app.domain import devices as device_service
from app.domain import events as event_service
from app.domain import licences as service
from app.domain.errors import InvalidInputError

router = APIRouter(prefix="/api/v1/admin/licences", tags=["admin-licences"])

CUSTOMER_ID_QUERY = Query(default=None)
STATUS_FILTER_QUERY = Query(default=None, alias="status")
SEARCH_QUERY = Query(default=None, max_length=200)


def _counts(session: Session, licence_id: uuid.UUID) -> tuple[int, int]:
    rows = session.execute(
        select(Device.status, func.count(Device.id))
        .where(
            Device.licence_id == licence_id,
            Device.status.in_(("active", "pending")),
        )
        .group_by(Device.status)
    ).all()
    counts = {str(row[0]): int(row[1]) for row in rows}
    return counts.get("active", 0), counts.get("pending", 0)


def licence_response(
    session: Session, licence: Licence, *, now: datetime | None = None
) -> dict[str, Any]:
    active, pending = _counts(session, licence.id)
    hint = event_service.licence_key_hint(session, licence.id)
    return licence_out(
        licence,
        active_devices=active,
        pending_devices=pending,
        key_hint=hint,
        now=now,
    )


@router.get("")
def list_licences_endpoint(
    _admin: Admin,
    session: DbSession,
    customer_id: uuid.UUID | None = CUSTOMER_ID_QUERY,
    status_filter: str | None = STATUS_FILTER_QUERY,
    search: str | None = SEARCH_QUERY,
) -> list[dict[str, object]]:
    current = utc_now()
    rows = service.list_licences(
        session, customer_id=customer_id, status=status_filter, search=search, now=current
    )
    output: list[dict[str, object]] = []
    for licence, active, pending in rows:
        hint = event_service.licence_key_hint(session, licence.id)
        output.append(
            licence_out(
                licence,
                active_devices=active,
                pending_devices=pending,
                key_hint=hint,
                now=current,
            )
        )
    return output


@router.post("", status_code=status.HTTP_201_CREATED)
def create_licence_endpoint(
    payload: LicenceCreateRequest, admin: Admin, session: DbSession
) -> dict[str, object]:
    created = service.create_licence(
        session,
        admin=admin,
        customer_id=payload.customer_id,
        expires_at=payload.expires_at,
        max_devices=payload.max_devices,
        offline_grace_days=payload.offline_grace_days,
        notes=payload.notes,
    )
    return {
        "licence": licence_response(session, created.licence),
        "activation_key": created.activation_key,
    }


@router.get("/{licence_id}")
def get_licence_endpoint(
    licence_id: uuid.UUID,
    _admin: Admin,
    session: DbSession,
) -> dict[str, object]:
    licence = service.get_licence(session, licence_id)
    return licence_response(session, licence)


@router.patch("/{licence_id}")
def patch_licence_endpoint(
    licence_id: uuid.UUID,
    payload: LicencePatchRequest,
    admin: Admin,
    session: DbSession,
) -> dict[str, object]:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise InvalidInputError("No fields to update.")
    licence = service.update_licence(
        session, admin=admin, licence_id=licence_id, changes=changes
    )
    return licence_response(session, licence)


@router.post("/{licence_id}/renew")
def renew_licence_endpoint(
    licence_id: uuid.UUID, payload: RenewRequest, admin: Admin, session: DbSession
) -> dict[str, object]:
    licence = service.renew_licence(
        session, admin=admin, licence_id=licence_id, days=payload.days
    )
    return licence_response(session, licence)


@router.post("/{licence_id}/suspend")
def suspend_licence_endpoint(
    licence_id: uuid.UUID, admin: Admin, session: DbSession
) -> dict[str, object]:
    licence = service.suspend_licence(session, admin=admin, licence_id=licence_id)
    return licence_response(session, licence)


@router.post("/{licence_id}/revoke")
def revoke_licence_endpoint(
    licence_id: uuid.UUID, admin: Admin, session: DbSession
) -> dict[str, object]:
    licence = service.revoke_licence(session, admin=admin, licence_id=licence_id)
    return licence_response(session, licence)


@router.post("/{licence_id}/reactivate")
def reactivate_licence_endpoint(
    licence_id: uuid.UUID, admin: Admin, session: DbSession
) -> dict[str, object]:
    licence = service.revive_licence(session, admin=admin, licence_id=licence_id)
    return licence_response(session, licence)


@router.patch("/{licence_id}/limits")
def limits_endpoint(
    licence_id: uuid.UUID, payload: LimitsRequest, admin: Admin, session: DbSession
) -> dict[str, object]:
    if payload.max_devices is None and payload.offline_grace_days is None:
        raise InvalidInputError("Give max_devices or offline_grace_days.")
    licence = service.set_limits(
        session,
        admin=admin,
        licence_id=licence_id,
        max_devices=payload.max_devices,
        offline_grace_days=payload.offline_grace_days,
    )
    return licence_response(session, licence)


@router.post("/{licence_id}/rotate-key")
def rotate_key_endpoint(
    licence_id: uuid.UUID, admin: Admin, session: DbSession
) -> dict[str, object]:
    created = service.rotate_key(session, admin=admin, licence_id=licence_id)
    return {
        "licence": licence_response(session, created.licence),
        "activation_key": created.activation_key,
    }


@router.get("/{licence_id}/devices")
def licence_devices_endpoint(
    licence_id: uuid.UUID, _admin: Admin, session: DbSession
) -> list[dict[str, object]]:
    service.get_licence(session, licence_id)
    devices = device_service.list_devices(session, licence_id=licence_id)
    return [device_out(item) for item in devices]


@router.get("/{licence_id}/events")
def licence_events_endpoint(
    licence_id: uuid.UUID,
    _admin: Admin,
    session: DbSession,
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict[str, object]]:
    service.get_licence(session, licence_id)
    rows = event_service.list_events(session, licence_id=str(licence_id), limit=limit)
    return [event_out(item) for item in rows]
