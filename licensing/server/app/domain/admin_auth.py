"""Admin accounts, bearer sessions and login lockout."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.clock import utc_now
from app.config import Settings
from app.db.models import AdminSession, AdminUser
from app.domain.audit import record_audit
from app.domain.errors import (
    AccountLockedError,
    AuthError,
    InvalidInputError,
    PermissionDeniedError,
)
from app.domain.security import hash_password, hash_token, new_session_token, verify_password

USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{2,49}$")


@dataclass(frozen=True)
class AdminContext:
    admin_id: uuid.UUID
    username: str
    full_name: str
    session_id: uuid.UUID


@dataclass(frozen=True)
class AdminLoginResult:
    token: str
    admin: AdminContext
    expires_at: datetime


def normalize_username(username: str) -> str:
    return username.strip().lower()


def create_admin(
    session: Session,
    *,
    username: str,
    password: str,
    full_name: str = "Administrator",
) -> AdminUser:
    """Create a licensing staff account. The CLI calls this on bootstrap."""
    normalized = normalize_username(username)
    if USERNAME_PATTERN.fullmatch(normalized) is None:
        raise InvalidInputError(
            "Username must be 3 to 50 characters: letters, digits, dot, dash or underscore."
        )
    if len(password) < 10:
        raise InvalidInputError("Password must have at least 10 characters.")
    if not full_name.strip():
        raise InvalidInputError("Full name must not be empty.")
    existing = session.scalar(select(AdminUser).where(AdminUser.username == normalized))
    if existing is not None:
        raise InvalidInputError("This admin username already exists.")
    admin = AdminUser(
        username=normalized,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        is_active=True,
    )
    session.add(admin)
    session.commit()
    return admin


def login(
    session: Session,
    *,
    username: str,
    password: str,
    settings: Settings,
    now: datetime | None = None,
) -> AdminLoginResult:
    """Check an admin password and open a session. Returns the raw token once."""
    current = now or utc_now()
    normalized = normalize_username(username)
    admin = session.scalar(select(AdminUser).where(AdminUser.username == normalized))
    if admin is None:
        raise AuthError("Invalid username or password.", code="invalid_credentials")
    if not admin.is_active:
        raise PermissionDeniedError("This admin account is disabled.", code="account_disabled")
    if admin.locked_until is not None and admin.locked_until > current:
        raise AccountLockedError(
            "Account locked after too many failed attempts. Try again later.",
            code="account_locked",
        )
    if not verify_password(admin.password_hash, password):
        admin.failed_login_count += 1
        if admin.failed_login_count >= settings.max_failed_login_attempts:
            admin.locked_until = current + timedelta(minutes=settings.account_lock_minutes)
            admin.failed_login_count = 0
            record_audit(
                session,
                admin_id=admin.id,
                admin_username=admin.username,
                action="admin.locked",
                target_type="admin_user",
                target_id=str(admin.id),
                summary="Admin account locked after failed sign-ins",
                now=current,
            )
        session.commit()
        raise AuthError("Invalid username or password.", code="invalid_credentials")
    admin.failed_login_count = 0
    admin.locked_until = None
    admin.last_login_at = current
    token = new_session_token()
    expires_at = current + timedelta(hours=settings.admin_session_hours)
    admin_session = AdminSession(
        admin_id=admin.id,
        token_hash=hash_token(token),
        created_at=current,
        last_seen_at=current,
        expires_at=expires_at,
    )
    session.add(admin_session)
    session.flush()
    record_audit(
        session,
        admin_id=admin.id,
        admin_username=admin.username,
        action="admin.login",
        target_type="admin_session",
        target_id=str(admin_session.id),
        summary="Admin signed in",
        now=current,
    )
    session.commit()
    context = AdminContext(
        admin_id=admin.id,
        username=admin.username,
        full_name=admin.full_name,
        session_id=admin_session.id,
    )
    return AdminLoginResult(token=token, admin=context, expires_at=expires_at)


def authenticate(
    session: Session, token: str, now: datetime | None = None
) -> AdminContext:
    """Validate an admin bearer token for one request."""
    current = now or utc_now()
    if not token:
        raise AuthError("Admin sign in required.", code="unauthorized")
    admin_session = session.scalar(
        select(AdminSession).where(AdminSession.token_hash == hash_token(token))
    )
    if admin_session is None or admin_session.revoked_at is not None:
        raise AuthError("Admin session is not valid. Sign in again.", code="unauthorized")
    if current >= admin_session.expires_at:
        raise AuthError("Admin session expired. Sign in again.", code="unauthorized")
    admin = admin_session.admin
    if not admin.is_active:
        raise PermissionDeniedError("This admin account is disabled.", code="account_disabled")
    admin_session.last_seen_at = current
    session.commit()
    return AdminContext(
        admin_id=admin.id,
        username=admin.username,
        full_name=admin.full_name,
        session_id=admin_session.id,
    )


def logout(session: Session, token: str, now: datetime | None = None) -> None:
    current = now or utc_now()
    admin_session = session.scalar(
        select(AdminSession).where(AdminSession.token_hash == hash_token(token))
    )
    if admin_session is None or admin_session.revoked_at is not None:
        return
    admin_session.revoked_at = current
    admin = admin_session.admin
    record_audit(
        session,
        admin_id=admin.id,
        admin_username=admin.username,
        action="admin.logout",
        target_type="admin_session",
        target_id=str(admin_session.id),
        summary="Admin signed out",
        now=current,
    )
    session.commit()
