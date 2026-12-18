"""Convert domain objects to API response models."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.api.schemas import AuditEntryOut, RoleOut, UserInfo, UserOut
from app.db.models import AuditLog, User
from app.domain.auth import AuthContext, RolePermissions, role_name_for


def user_info(context: AuthContext) -> UserInfo:
    return UserInfo(
        id=context.user_id,
        username=context.username,
        full_name=context.full_name,
        role=context.role_name,
        permissions=sorted(context.permissions),
        must_change_password=context.must_change_password,
    )


def user_out(session: Session, user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=role_name_for(session, user.role_id),
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        failed_login_count=user.failed_login_count,
        locked_until=user.locked_until,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def role_out(item: RolePermissions) -> RoleOut:
    return RoleOut(
        id=item.role.id,
        name=item.role.name,
        description=item.role.description,
        is_system=item.role.is_system,
        permissions=sorted(item.permissions),
    )


def audit_entry_out(entry: AuditLog) -> AuditEntryOut:
    return AuditEntryOut(
        seq=entry.seq,
        id=entry.id,
        created_at=entry.created_at,
        user_id=entry.user_id,
        username=entry.username,
        action=entry.action,
        entity_type=entry.entity_type,
        entity_id=entry.entity_id,
        summary=entry.summary,
        detail=entry.detail,
        prev_hash=entry.prev_hash,
        entry_hash=entry.entry_hash,
    )
