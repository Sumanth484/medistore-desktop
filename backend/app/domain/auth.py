"""User accounts, roles, permissions, login and sessions."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_ACCOUNT_LOCKED,
    ACTION_LOGIN,
    ACTION_LOGIN_FAILED,
    ACTION_LOGOUT,
    ACTION_OWNER_CREATED,
    ACTION_PASSWORD_CHANGED,
    ACTION_PASSWORD_RESET,
    ACTION_ROLE_PERMISSIONS_UPDATED,
    ACTION_SESSION_UNLOCKED,
    ACTION_USER_CREATED,
    ACTION_USER_UNLOCKED,
    ACTION_USER_UPDATED,
    Actor,
    append_audit_entry,
)
from app.common.clock import utc_now
from app.common.security import (
    hash_password,
    hash_session_token,
    new_session_token,
    verify_password,
)
from app.config import Settings
from app.db.models import Permission, Role, RolePermission, User, UserSession
from app.db.transaction import immediate_transaction
from app.domain.errors import (
    AccountDisabledError,
    AccountLockedError,
    AlreadyInitializedError,
    DomainError,
    DuplicateUsernameError,
    InvalidCredentialsError,
    InvalidInputError,
    NotFoundError,
    SessionInvalidError,
    SessionLockedError,
)
from app.domain.permissions import OWNER_ROLE, PERM_ADMINISTER

USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{2,49}$")
MIN_PASSWORD_LENGTH = 8


@dataclass(frozen=True)
class AuthContext:
    """The signed-in user for one authenticated request."""

    user_id: uuid.UUID
    username: str
    full_name: str
    role_id: uuid.UUID
    role_name: str
    permissions: frozenset[str]
    session_id: uuid.UUID
    expires_at: datetime
    must_change_password: bool

    @property
    def actor(self) -> Actor:
        return Actor(user_id=self.user_id, username=self.username)


@dataclass(frozen=True)
class LoginResult:
    token: str
    context: AuthContext


@dataclass(frozen=True)
class RolePermissions:
    role: Role
    permissions: frozenset[str]


def normalize_username(username: str) -> str:
    return username.strip().lower()


def _validate_username(username: str) -> str:
    normalized = normalize_username(username)
    if USERNAME_PATTERN.fullmatch(normalized) is None:
        raise InvalidInputError(
            "Username must be 3 to 50 characters: letters, digits, dot, dash or underscore."
        )
    return normalized


def _validate_full_name(full_name: str) -> str:
    cleaned = full_name.strip()
    if not cleaned:
        raise InvalidInputError("Full name must not be empty.")
    return cleaned


def _validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise InvalidInputError(f"Password must have at least {MIN_PASSWORD_LENGTH} characters.")


def _role_by_name(session: Session, role_name: str) -> Role:
    role = session.scalar(select(Role).where(Role.name == role_name))
    if role is None:
        raise InvalidInputError(f"Unknown role: {role_name}")
    return role


def _get_user(session: Session, user_id: uuid.UUID) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    return user


def _permissions_for_role(session: Session, role_id: uuid.UUID) -> frozenset[str]:
    codes = session.scalars(
        select(RolePermission.permission_code).where(RolePermission.role_id == role_id)
    ).all()
    return frozenset(codes)


def role_name_for(session: Session, role_id: uuid.UUID) -> str:
    role = session.get(Role, role_id)
    return role.name if role is not None else ""


def _context_for(session: Session, user: User, user_session: UserSession) -> AuthContext:
    role = session.get(Role, user.role_id)
    if role is None:
        raise NotFoundError("Role not found for this account.")
    return AuthContext(
        user_id=user.id,
        username=user.username,
        full_name=user.full_name,
        role_id=role.id,
        role_name=role.name,
        permissions=_permissions_for_role(session, role.id),
        session_id=user_session.id,
        expires_at=user_session.expires_at,
        must_change_password=user.must_change_password,
    )


def _revoke_user_sessions(session: Session, user_id: uuid.UUID, now: datetime) -> None:
    active = session.scalars(
        select(UserSession).where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
    ).all()
    for item in active:
        item.revoked_at = now


def _count_other_active_owners(session: Session, user_id: uuid.UUID) -> int:
    count = session.scalar(
        select(func.count())
        .select_from(User)
        .join(Role, User.role_id == Role.id)
        .where(
            Role.name == OWNER_ROLE,
            User.is_active.is_(True),
            User.id != user_id,
        )
    )
    return count or 0


def create_first_owner(session: Session, username: str, full_name: str, password: str) -> User:
    """Create the first Owner account on a clean database."""
    with immediate_transaction(session):
        existing = session.scalar(select(func.count()).select_from(User))
        if existing:
            raise AlreadyInitializedError("An owner account already exists.")
        user = _insert_user(
            session,
            username=username,
            full_name=full_name,
            password=password,
            role_name=OWNER_ROLE,
            must_change_password=False,
        )
        append_audit_entry(
            session,
            action=ACTION_OWNER_CREATED,
            actor=Actor(user_id=user.id, username=user.username),
            entity_type="user",
            entity_id=str(user.id),
            summary="Created the first Owner account",
        )
    return user


def create_user(
    session: Session,
    *,
    username: str,
    full_name: str,
    password: str,
    role_name: str = "Cashier",
    must_change_password: bool = True,
    actor: Actor | None = None,
) -> User:
    """Owner creates a staff account. Only one Owner account is allowed per shop."""
    if role_name == OWNER_ROLE:
        raise InvalidInputError(
            "Only one Owner account is allowed. Choose Manager, Pharmacist, Cashier or Inventory."
        )
    with immediate_transaction(session):
        user = _insert_user(
            session,
            username=username,
            full_name=full_name,
            password=password,
            role_name=role_name,
            must_change_password=must_change_password,
        )
        append_audit_entry(
            session,
            action=ACTION_USER_CREATED,
            actor=actor,
            entity_type="user",
            entity_id=str(user.id),
            summary=f"Created user {user.username} with role {role_name}",
            detail={"role": role_name},
        )
    return user


def _insert_user(
    session: Session,
    *,
    username: str,
    full_name: str,
    password: str,
    role_name: str,
    must_change_password: bool,
) -> User:
    normalized = _validate_username(username)
    cleaned_name = _validate_full_name(full_name)
    _validate_password(password)
    role = _role_by_name(session, role_name)
    duplicate = session.scalar(select(User).where(User.username == normalized))
    if duplicate is not None:
        raise DuplicateUsernameError("This username is already in use.")
    user = User(
        username=normalized,
        full_name=cleaned_name,
        password_hash=hash_password(password),
        role_id=role.id,
        is_active=True,
        must_change_password=must_change_password,
    )
    session.add(user)
    session.flush()
    return user


def list_users(session: Session) -> list[User]:
    return list(session.scalars(select(User).order_by(User.username)).all())


def update_user(
    session: Session,
    user_id: uuid.UUID,
    *,
    full_name: str | None = None,
    role_name: str | None = None,
    is_active: bool | None = None,
    actor: Actor | None = None,
) -> User:
    """Change a user's name, role or active state. Keeps at least one active Owner."""
    with immediate_transaction(session):
        user = _get_user(session, user_id)
        current_role_name = role_name_for(session, user.role_id)
        new_role: Role | None = None
        if role_name is not None:
            new_role = _role_by_name(session, role_name)
            if new_role.name == OWNER_ROLE and current_role_name != OWNER_ROLE:
                raise InvalidInputError("Only one Owner account is allowed.")
        resulting_active = user.is_active if is_active is None else is_active
        resulting_role_name = role_name if role_name is not None else current_role_name
        will_be_active_owner = resulting_active and resulting_role_name == OWNER_ROLE
        losing_owner = (
            user.is_active and current_role_name == OWNER_ROLE and not will_be_active_owner
        )
        if losing_owner and _count_other_active_owners(session, user.id) == 0:
            raise InvalidInputError("At least one active Owner account is required.")
        changes: dict[str, object] = {}
        if full_name is not None:
            user.full_name = _validate_full_name(full_name)
            changes["full_name"] = user.full_name
        if new_role is not None:
            user.role_id = new_role.id
            changes["role"] = new_role.name
        if is_active is not None:
            user.is_active = is_active
            changes["is_active"] = is_active
            if not is_active:
                _revoke_user_sessions(session, user.id, utc_now())
        append_audit_entry(
            session,
            action=ACTION_USER_UPDATED,
            actor=actor,
            entity_type="user",
            entity_id=str(user.id),
            summary=f"Updated user {user.username}",
            detail=changes,
        )
    return user


def reset_password(
    session: Session,
    user_id: uuid.UUID,
    new_password: str,
    actor: Actor | None = None,
) -> User:
    """Owner resets a staff password. Ends existing sessions and clears a lock."""
    with immediate_transaction(session):
        user = _get_user(session, user_id)
        _validate_password(new_password)
        user.password_hash = hash_password(new_password)
        user.must_change_password = True
        user.failed_login_count = 0
        user.locked_until = None
        _revoke_user_sessions(session, user.id, utc_now())
        append_audit_entry(
            session,
            action=ACTION_PASSWORD_RESET,
            actor=actor,
            entity_type="user",
            entity_id=str(user.id),
            summary=f"Reset password for user {user.username}",
        )
    return user


def change_password(
    session: Session,
    user_id: uuid.UUID,
    current_password: str,
    new_password: str,
    *,
    keep_session_id: uuid.UUID | None = None,
    actor: Actor | None = None,
) -> User:
    """Let a signed-in user change their own password."""
    with immediate_transaction(session):
        user = _get_user(session, user_id)
        if not verify_password(user.password_hash, current_password):
            raise InvalidCredentialsError("Current password is wrong.")
        _validate_password(new_password)
        user.password_hash = hash_password(new_password)
        user.must_change_password = False
        user.failed_login_count = 0
        user.locked_until = None
        now = utc_now()
        sessions = session.scalars(
            select(UserSession).where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
            )
        ).all()
        for item in sessions:
            if keep_session_id is not None and item.id == keep_session_id:
                continue
            item.revoked_at = now
        append_audit_entry(
            session,
            action=ACTION_PASSWORD_CHANGED,
            actor=actor,
            entity_type="user",
            entity_id=str(user.id),
            summary=f"Changed password for user {user.username}",
            now=now,
        )
    return user


def unlock_user(session: Session, user_id: uuid.UUID, actor: Actor | None = None) -> User:
    """Owner unlocks an account locked by failed logins."""
    with immediate_transaction(session):
        user = _get_user(session, user_id)
        user.failed_login_count = 0
        user.locked_until = None
        append_audit_entry(
            session,
            action=ACTION_USER_UNLOCKED,
            actor=actor,
            entity_type="user",
            entity_id=str(user.id),
            summary=f"Unlocked user {user.username}",
        )
    return user


def list_roles(session: Session) -> list[RolePermissions]:
    roles = session.scalars(select(Role).order_by(Role.name)).all()
    return [
        RolePermissions(role=role, permissions=_permissions_for_role(session, role.id))
        for role in roles
    ]


def set_role_permissions(
    session: Session,
    role_id: uuid.UUID,
    permission_codes: list[str],
    actor: Actor | None = None,
) -> RolePermissions:
    """Replace the permissions of one role. The Owner role keeps admin rights."""
    with immediate_transaction(session):
        role = session.get(Role, role_id)
        if role is None:
            raise NotFoundError("Role not found.")
        known = set(session.scalars(select(Permission.code)).all())
        unknown = sorted(set(permission_codes) - known)
        if unknown:
            raise InvalidInputError(f"Unknown permission: {', '.join(unknown)}")
        if role.name == OWNER_ROLE and PERM_ADMINISTER not in permission_codes:
            raise InvalidInputError("The Owner role must keep the administer permission.")
        existing = session.scalars(
            select(RolePermission).where(RolePermission.role_id == role_id)
        ).all()
        for item in existing:
            session.delete(item)
        session.flush()
        for code in sorted(set(permission_codes)):
            session.add(RolePermission(role_id=role_id, permission_code=code))
        append_audit_entry(
            session,
            action=ACTION_ROLE_PERMISSIONS_UPDATED,
            actor=actor,
            entity_type="role",
            entity_id=str(role.id),
            summary=f"Updated permissions for role {role.name}",
            detail={"role": role.name, "permissions": sorted(set(permission_codes))},
        )
    return RolePermissions(role=role, permissions=frozenset(permission_codes))


def login(
    session: Session,
    username: str,
    password: str,
    settings: Settings,
    now: datetime | None = None,
) -> LoginResult:
    """Check credentials and open a session. Returns the raw token once."""
    current = now or utc_now()
    normalized = normalize_username(username)
    error: DomainError | None = None
    result: LoginResult | None = None
    with immediate_transaction(session):
        user = session.scalar(select(User).where(User.username == normalized))
        if user is None:
            append_audit_entry(
                session,
                action=ACTION_LOGIN_FAILED,
                actor=Actor(user_id=None, username=normalized),
                summary="Failed sign-in: unknown username",
                now=current,
            )
            error = InvalidCredentialsError("Invalid username or password.")
        elif not user.is_active:
            append_audit_entry(
                session,
                action=ACTION_LOGIN_FAILED,
                actor=Actor(user_id=user.id, username=user.username),
                summary="Failed sign-in: account disabled",
                now=current,
            )
            error = AccountDisabledError("This account is disabled.")
        elif user.locked_until is not None and user.locked_until > current:
            error = AccountLockedError(
                "Account locked after too many failed attempts. Ask the owner."
            )
        elif not verify_password(user.password_hash, password):
            user.failed_login_count += 1
            append_audit_entry(
                session,
                action=ACTION_LOGIN_FAILED,
                actor=Actor(user_id=user.id, username=user.username),
                summary="Failed sign-in: wrong password",
                detail={"failed_attempts": user.failed_login_count},
                now=current,
            )
            if user.failed_login_count >= settings.max_failed_login_attempts:
                user.locked_until = current + timedelta(minutes=settings.account_lock_minutes)
                append_audit_entry(
                    session,
                    action=ACTION_ACCOUNT_LOCKED,
                    actor=Actor(user_id=user.id, username=user.username),
                    entity_type="user",
                    entity_id=str(user.id),
                    summary="Account locked after failed sign-ins",
                    now=current,
                )
            error = InvalidCredentialsError("Invalid username or password.")
        else:
            user.failed_login_count = 0
            user.locked_until = None
            user.last_login_at = current
            token = new_session_token()
            user_session = UserSession(
                user_id=user.id,
                token_hash=hash_session_token(token),
                created_at=current,
                last_seen_at=current,
                expires_at=current + timedelta(hours=settings.session_hours),
            )
            session.add(user_session)
            session.flush()
            context = _context_for(session, user, user_session)
            append_audit_entry(
                session,
                action=ACTION_LOGIN,
                actor=Actor(user_id=user.id, username=user.username),
                entity_type="user",
                entity_id=str(user.id),
                summary="Signed in",
                now=current,
            )
            result = LoginResult(token=token, context=context)
    if error is not None:
        raise error
    if result is None:
        raise RuntimeError("Login did not finish.")
    return result


def _load_session(session: Session, token: str, now: datetime) -> tuple[UserSession, User]:
    if not token:
        raise SessionInvalidError("Sign in required.")
    user_session = session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_session_token(token))
    )
    if user_session is None or user_session.revoked_at is not None:
        raise SessionInvalidError("Session is not valid. Sign in again.")
    if now >= user_session.expires_at:
        raise SessionInvalidError("Session expired. Sign in again.")
    user = session.get(User, user_session.user_id)
    if user is None:
        raise SessionInvalidError("Session is not valid. Sign in again.")
    if not user.is_active:
        raise AccountDisabledError("This account is disabled.")
    return user_session, user


def authenticate(
    session: Session, token: str, settings: Settings, now: datetime | None = None
) -> AuthContext:
    """Validate a session token for one request and record activity."""
    current = now or utc_now()
    with immediate_transaction(session):
        user_session, user = _load_session(session, token, current)
        idle_limit = timedelta(minutes=settings.session_idle_minutes)
        if current - user_session.last_seen_at > idle_limit:
            raise SessionLockedError("Session locked after idle time. Unlock with your password.")
        user_session.last_seen_at = current
        context = _context_for(session, user, user_session)
    return context


def unlock_session(
    session: Session,
    token: str,
    password: str,
    settings: Settings,
    now: datetime | None = None,
) -> AuthContext:
    """Unlock an idle session after the user enters the correct password."""
    _ = settings
    current = now or utc_now()
    with immediate_transaction(session):
        user_session, user = _load_session(session, token, current)
        if not verify_password(user.password_hash, password):
            raise InvalidCredentialsError("Wrong password.")
        user_session.last_seen_at = current
        context = _context_for(session, user, user_session)
        append_audit_entry(
            session,
            action=ACTION_SESSION_UNLOCKED,
            actor=Actor(user_id=user.id, username=user.username),
            entity_type="user",
            entity_id=str(user.id),
            summary="Unlocked idle session",
            now=current,
        )
    return context


def logout(session: Session, token: str, now: datetime | None = None) -> None:
    """Revoke a session. Unknown tokens are ignored."""
    if not token:
        return
    current = now or utc_now()
    with immediate_transaction(session):
        user_session = session.scalar(
            select(UserSession).where(UserSession.token_hash == hash_session_token(token))
        )
        if user_session is not None and user_session.revoked_at is None:
            user_session.revoked_at = current
            user = session.get(User, user_session.user_id)
            actor = Actor(user_id=user.id, username=user.username) if user is not None else None
            append_audit_entry(
                session,
                action=ACTION_LOGOUT,
                actor=actor,
                entity_type="user",
                entity_id=str(user.id) if user is not None else None,
                summary="Signed out",
                now=current,
            )
