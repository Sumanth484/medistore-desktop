"""Shop settings endpoints: any signed-in user can read, only the owner can edit."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends

from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.schemas import SettingsResponse
from app.domain.auth import AuthContext
from app.domain.permissions import PERM_ADMINISTER
from app.domain.shop_settings import (
    SettingGroup,
    get_all_settings,
    get_setting_group,
    update_setting_group,
)

router = APIRouter(prefix="/settings", tags=["settings"])

AdminUser = Annotated[AuthContext, Depends(require_permission(PERM_ADMINISTER))]


@router.get("", response_model=SettingsResponse)
def get_settings_endpoint(_user: CurrentUser, session: DbSession) -> SettingsResponse:
    values = {group.value: model for group, model in get_all_settings(session).items()}
    return SettingsResponse.model_validate(values)


@router.get("/{group}", response_model=None)
def get_setting_group_endpoint(
    group: SettingGroup, _user: CurrentUser, session: DbSession
) -> dict[str, Any]:
    return get_setting_group(session, group).model_dump(mode="json")


@router.put("/{group}", response_model=None)
def update_setting_group_endpoint(
    group: SettingGroup,
    payload: Annotated[dict[str, Any], Body()],
    admin: AdminUser,
    session: DbSession,
) -> dict[str, Any]:
    saved = update_setting_group(session, group, payload, actor=admin.actor)
    return saved.model_dump(mode="json")
