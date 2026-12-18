"""Owner-only audit log endpoints: verify the chain and list recent entries."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbSession, require_permission
from app.api.schemas import AuditEntryOut, AuditVerifyResponse
from app.api.serializers import audit_entry_out
from app.audit.service import list_audit_entries, verify_audit_chain
from app.domain.auth import AuthContext
from app.domain.permissions import PERM_ADMINISTER

router = APIRouter(prefix="/audit", tags=["audit"])

AdminUser = Annotated[AuthContext, Depends(require_permission(PERM_ADMINISTER))]


@router.get("/verify", response_model=AuditVerifyResponse)
def verify_audit_endpoint(_admin: AdminUser, session: DbSession) -> AuditVerifyResponse:
    check = verify_audit_chain(session)
    return AuditVerifyResponse(
        valid=check.valid,
        entries=check.entries,
        broken_at_seq=check.broken_at_seq,
        head_hash=check.head_hash,
    )


@router.get("", response_model=list[AuditEntryOut])
def list_audit_endpoint(
    _admin: AdminUser,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditEntryOut]:
    return [audit_entry_out(entry) for entry in list_audit_entries(session, limit)]
