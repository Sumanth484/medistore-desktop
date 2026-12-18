"""Owner-only role and permission endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import DbSession, require_permission
from app.api.schemas import RoleOut, RolePermissionsUpdateRequest
from app.api.serializers import role_out
from app.domain.auth import AuthContext, list_roles, set_role_permissions
from app.domain.permissions import PERM_ADMINISTER

router = APIRouter(prefix="/roles", tags=["roles"])

AdminUser = Annotated[AuthContext, Depends(require_permission(PERM_ADMINISTER))]


@router.get("", response_model=list[RoleOut])
def list_roles_endpoint(_admin: AdminUser, session: DbSession) -> list[RoleOut]:
    return [role_out(item) for item in list_roles(session)]


@router.put("/{role_id}/permissions", response_model=RoleOut)
def update_role_permissions_endpoint(
    role_id: uuid.UUID,
    payload: RolePermissionsUpdateRequest,
    admin: AdminUser,
    session: DbSession,
) -> RoleOut:
    return role_out(set_role_permissions(session, role_id, payload.permissions, actor=admin.actor))
