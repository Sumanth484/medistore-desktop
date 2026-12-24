"""Admin device endpoints: list, deactivate, reactivate, pending requests, replacement."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query

from app.api.deps import Admin, DbSession
from app.api.schemas import ApproveReplacementRequest
from app.api.serializers import device_out
from app.domain import devices as service

router = APIRouter(prefix="/api/v1/admin/devices", tags=["admin-devices"])

LICENCE_ID_QUERY = Query(default=None)
STATUS_FILTER_QUERY = Query(default=None, alias="status")


@router.get("")
def list_devices_endpoint(
    _admin: Admin,
    session: DbSession,
    licence_id: uuid.UUID | None = LICENCE_ID_QUERY,
    status_filter: str | None = STATUS_FILTER_QUERY,
) -> list[dict[str, object]]:
    rows = service.list_devices(session, licence_id=licence_id, status=status_filter)
    return [device_out(item) for item in rows]


@router.get("/pending")
def pending_devices_endpoint(
    _admin: Admin,
    session: DbSession,
    licence_id: uuid.UUID | None = LICENCE_ID_QUERY,
) -> list[dict[str, object]]:
    rows = service.pending_devices(session, licence_id=licence_id)
    return [device_out(item) for item in rows]


@router.post("/{device_row_id}/deactivate")
def deactivate_device_endpoint(
    device_row_id: uuid.UUID, admin: Admin, session: DbSession
) -> dict[str, object]:
    device = service.deactivate_device(session, admin=admin, device_row_id=device_row_id)
    return device_out(device)


@router.post("/{device_row_id}/reactivate")
def reactivate_device_endpoint(
    device_row_id: uuid.UUID, admin: Admin, session: DbSession
) -> dict[str, object]:
    device = service.reactivate_device(session, admin=admin, device_row_id=device_row_id)
    return device_out(device)


@router.post("/{device_row_id}/approve-replacement")
def approve_replacement_endpoint(
    device_row_id: uuid.UUID,
    payload: ApproveReplacementRequest,
    admin: Admin,
    session: DbSession,
) -> dict[str, object]:
    device = service.approve_replacement(
        session,
        admin=admin,
        device_row_id=device_row_id,
        replace_device_id=payload.replace_device_id,
    )
    return device_out(device)


@router.post("/{device_row_id}/reject")
def reject_device_endpoint(
    device_row_id: uuid.UUID, admin: Admin, session: DbSession
) -> dict[str, object]:
    device = service.reject_device(session, admin=admin, device_row_id=device_row_id)
    return device_out(device)
