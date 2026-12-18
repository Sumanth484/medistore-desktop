"""Owner-only staff account management endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import DbSession, require_permission
from app.api.schemas import (
    ResetPasswordRequest,
    UserCreateRequest,
    UserOut,
    UserUpdateRequest,
)
from app.api.serializers import user_out
from app.domain.auth import (
    AuthContext,
    create_user,
    list_users,
    reset_password,
    unlock_user,
    update_user,
)
from app.domain.permissions import PERM_ADMINISTER

router = APIRouter(prefix="/users", tags=["users"])

AdminUser = Annotated[AuthContext, Depends(require_permission(PERM_ADMINISTER))]


@router.get("", response_model=list[UserOut])
def list_users_endpoint(_admin: AdminUser, session: DbSession) -> list[UserOut]:
    return [user_out(session, user) for user in list_users(session)]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user_endpoint(
    payload: UserCreateRequest, admin: AdminUser, session: DbSession
) -> UserOut:
    user = create_user(
        session,
        username=payload.username,
        full_name=payload.full_name,
        password=payload.password,
        role_name=payload.role,
        must_change_password=payload.must_change_password,
        actor=admin.actor,
    )
    return user_out(session, user)


@router.patch("/{user_id}", response_model=UserOut)
def update_user_endpoint(
    user_id: uuid.UUID, payload: UserUpdateRequest, admin: AdminUser, session: DbSession
) -> UserOut:
    user = update_user(
        session,
        user_id,
        full_name=payload.full_name,
        role_name=payload.role,
        is_active=payload.is_active,
        actor=admin.actor,
    )
    return user_out(session, user)


@router.post("/{user_id}/reset-password", response_model=UserOut)
def reset_password_endpoint(
    user_id: uuid.UUID, payload: ResetPasswordRequest, admin: AdminUser, session: DbSession
) -> UserOut:
    user = reset_password(session, user_id, payload.new_password, actor=admin.actor)
    return user_out(session, user)


@router.post("/{user_id}/unlock", response_model=UserOut)
def unlock_user_endpoint(user_id: uuid.UUID, admin: AdminUser, session: DbSession) -> UserOut:
    user = unlock_user(session, user_id, actor=admin.actor)
    return user_out(session, user)
