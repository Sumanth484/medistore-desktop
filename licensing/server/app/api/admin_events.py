"""Admin overview, licence events and audit history."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.api.deps import Admin, DbSession
from app.api.serializers import audit_out, event_out
from app.domain import events as service

router = APIRouter(prefix="/api/v1/admin", tags=["admin-overview"])


@router.get("/overview")
def overview_endpoint(_admin: Admin, session: DbSession) -> dict[str, Any]:
    return service.overview(session)


@router.get("/events")
def events_endpoint(
    _admin: Admin,
    session: DbSession,
    licence_id: str | None = Query(default=None, max_length=64),
    event_type: str | None = Query(default=None, max_length=60),
    search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict[str, object]]:
    rows = service.list_events(
        session, licence_id=licence_id, event_type=event_type, search=search, limit=limit
    )
    return [event_out(item) for item in rows]


@router.get("/audit")
def audit_endpoint(
    _admin: Admin,
    session: DbSession,
    action: str | None = Query(default=None, max_length=100),
    search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict[str, object]]:
    rows = service.list_audit(session, action=action, search=search, limit=limit)
    return [audit_out(item) for item in rows]
