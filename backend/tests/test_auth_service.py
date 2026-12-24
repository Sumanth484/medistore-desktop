import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.security import hash_session_token
from app.config import Settings
from app.db.models import Permission, Role, RolePermission, UserSession
from app.domain.auth import (
    authenticate,
    create_first_owner,
    create_user,
    list_roles,
    login,
    logout,
    reset_password,
    set_role_permissions,
    unlock_session,
    unlock_user,
    update_user,
)
from app.domain.errors import (
    AccountDisabledError,
    AccountLockedError,
    AlreadyInitializedError,
    DuplicateUsernameError,
    InvalidCredentialsError,
    InvalidInputError,
    SessionInvalidError,
    SessionLockedError,
)
from app.domain.permissions import (
    ALL_PERMISSIONS,
    DEFAULT_ROLES,
    PERM_ADMINISTER,
    PERM_BILL_SALES,
    PERM_DISCOUNT_ABOVE_LIMIT,
    PERMISSION_CATALOG,
    seed_default_roles,
)

T0 = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)
PASSWORD = "strong-pass-1"


def _owner(session: Session) -> uuid.UUID:
    user = create_first_owner(session, "owner", "Shop Owner", PASSWORD)
    return user.id


def test_seed_defaults_creates_roles_permissions_and_is_idempotent(
    db_session: Session,
) -> None:
    seed_default_roles(db_session)
    roles = {role.name: role for role in db_session.scalars(select(Role)).all()}
    permissions = db_session.scalars(select(Permission)).all()
    links = db_session.scalars(select(RolePermission)).all()
    assert set(roles) == set(DEFAULT_ROLES)
    assert len(permissions) == len(PERMISSION_CATALOG)
    assert len(links) == sum(len(codes) for _description, codes in DEFAULT_ROLES.values())
    owner_links = {link.permission_code for link in links if link.role_id == roles["Owner"].id}
    assert owner_links == ALL_PERMISSIONS


def test_create_first_owner_once(db_session: Session) -> None:
    owner = create_first_owner(db_session, "Owner", "Shop Owner", PASSWORD)
    assert owner.username == "owner"
    assert owner.must_change_password is False
    role = db_session.get(Role, owner.role_id)
    assert role is not None and role.name == "Owner"
    with pytest.raises(AlreadyInitializedError):
        create_first_owner(db_session, "second", "Second Owner", PASSWORD)


def test_create_user_validates_input_and_duplicates(db_session: Session) -> None:
    _owner(db_session)
    user = create_user(
        db_session, username="Asha.K", full_name="Asha K", password=PASSWORD, role_name="Cashier"
    )
    assert user.username == "asha.k"
    assert db_session.get(Role, user.role_id) is not None
    with pytest.raises(DuplicateUsernameError):
        create_user(
            db_session,
            username="ASHA.K",
            full_name="Asha Again",
            password=PASSWORD,
            role_name="Cashier",
        )
    with pytest.raises(InvalidInputError):
        create_user(
            db_session,
            username="short-pass",
            full_name="Short Pass",
            password="123",
            role_name="Cashier",
        )
    with pytest.raises(InvalidInputError):
        create_user(
            db_session,
            username="no-role",
            full_name="No Role",
            password=PASSWORD,
            role_name="Unknown",
        )
    with pytest.raises(InvalidInputError):
        create_user(
            db_session,
            username="bad name!",
            full_name="Bad Name",
            password=PASSWORD,
            role_name="Cashier",
        )


def test_login_stores_only_token_hash_and_returns_permissions(
    db_session: Session, settings: Settings
) -> None:
    _owner(db_session)
    result = login(db_session, "owner", PASSWORD, settings, now=T0)
    stored = db_session.scalars(select(UserSession)).all()
    assert len(stored) == 1
    assert stored[0].token_hash == hash_session_token(result.token)
    assert stored[0].token_hash != result.token
    assert result.context.role_name == "Owner"
    assert result.context.permissions == ALL_PERMISSIONS
    assert result.context.expires_at == T0 + timedelta(hours=12)
    assert result.context.must_change_password is False


def test_login_failures_lock_account_until_owner_unlocks(
    db_session: Session, settings: Settings
) -> None:
    _owner(db_session)
    cashier = create_user(
        db_session, username="cashier", full_name="Cashier", password=PASSWORD, role_name="Cashier"
    )
    for _ in range(4):
        with pytest.raises(InvalidCredentialsError):
            login(db_session, "cashier", "wrong-pass", settings, now=T0)
    db_session.refresh(cashier)
    assert cashier.failed_login_count == 4
    assert cashier.locked_until is None
    with pytest.raises(InvalidCredentialsError):
        login(db_session, "cashier", "wrong-pass", settings, now=T0)
    db_session.refresh(cashier)
    assert cashier.failed_login_count == 5
    assert cashier.locked_until == T0 + timedelta(minutes=15)
    with pytest.raises(AccountLockedError):
        login(db_session, "cashier", PASSWORD, settings, now=T0 + timedelta(minutes=1))
    unlock_user(db_session, cashier.id)
    db_session.refresh(cashier)
    assert cashier.failed_login_count == 0
    assert cashier.locked_until is None
    login(db_session, "cashier", PASSWORD, settings, now=T0 + timedelta(minutes=2))


def test_account_lock_ends_after_lock_minutes(db_session: Session, settings: Settings) -> None:
    _owner(db_session)
    create_user(
        db_session, username="cashier", full_name="Cashier", password=PASSWORD, role_name="Cashier"
    )
    for _ in range(settings.max_failed_login_attempts):
        with pytest.raises(InvalidCredentialsError):
            login(db_session, "cashier", "wrong-pass", settings, now=T0)
    later = T0 + timedelta(minutes=settings.account_lock_minutes + 1)
    result = login(db_session, "cashier", PASSWORD, settings, now=later)
    assert result.context.username == "cashier"


def test_disabled_account_cannot_login_and_loses_sessions(
    db_session: Session, settings: Settings
) -> None:
    _owner(db_session)
    cashier = create_user(
        db_session, username="cashier", full_name="Cashier", password=PASSWORD, role_name="Cashier"
    )
    token = login(db_session, "cashier", PASSWORD, settings, now=T0).token
    update_user(db_session, cashier.id, is_active=False)
    with pytest.raises(SessionInvalidError):
        authenticate(db_session, token, settings, now=T0 + timedelta(seconds=10))
    with pytest.raises(AccountDisabledError):
        login(db_session, "cashier", PASSWORD, settings, now=T0 + timedelta(seconds=20))


def test_authenticate_rechecks_account_state_every_request(
    db_session: Session, settings: Settings
) -> None:
    _owner(db_session)
    cashier = create_user(
        db_session, username="cashier", full_name="Cashier", password=PASSWORD, role_name="Cashier"
    )
    token = login(db_session, "cashier", PASSWORD, settings, now=T0).token
    cashier.is_active = False
    db_session.commit()
    with pytest.raises(AccountDisabledError):
        authenticate(db_session, token, settings, now=T0 + timedelta(seconds=10))


def test_idle_session_locks_and_unlocks_with_password(
    db_session: Session, settings: Settings
) -> None:
    _owner(db_session)
    token = login(db_session, "owner", PASSWORD, settings, now=T0).token
    active = authenticate(db_session, token, settings, now=T0 + timedelta(minutes=4))
    assert active.username == "owner"
    locked_at = T0 + timedelta(minutes=10)
    with pytest.raises(SessionLockedError):
        authenticate(db_session, token, settings, now=locked_at)
    with pytest.raises(InvalidCredentialsError):
        unlock_session(db_session, token, "wrong-pass", settings, now=locked_at)
    unlocked = unlock_session(db_session, token, PASSWORD, settings, now=locked_at)
    assert unlocked.username == "owner"
    after = authenticate(db_session, token, settings, now=locked_at + timedelta(minutes=1))
    assert after.username == "owner"


def test_session_expires_after_twelve_hours(db_session: Session, settings: Settings) -> None:
    long_idle = settings.model_copy(update={"session_idle_minutes": 24 * 60})
    _owner(db_session)
    token = login(db_session, "owner", PASSWORD, long_idle, now=T0).token
    active = authenticate(db_session, token, long_idle, now=T0 + timedelta(hours=11))
    assert active.username == "owner"
    with pytest.raises(SessionInvalidError):
        authenticate(db_session, token, long_idle, now=T0 + timedelta(hours=12, seconds=1))
    with pytest.raises(SessionInvalidError):
        authenticate(db_session, token, long_idle, now=T0 + timedelta(hours=12, seconds=2))


def test_logout_revokes_session(db_session: Session, settings: Settings) -> None:
    _owner(db_session)
    token = login(db_session, "owner", PASSWORD, settings, now=T0).token
    logout(db_session, token, now=T0 + timedelta(seconds=5))
    with pytest.raises(SessionInvalidError):
        authenticate(db_session, token, settings, now=T0 + timedelta(seconds=10))


def test_reset_password_revokes_sessions(db_session: Session, settings: Settings) -> None:
    _owner(db_session)
    cashier = create_user(
        db_session, username="cashier", full_name="Cashier", password=PASSWORD, role_name="Cashier"
    )
    token = login(db_session, "cashier", PASSWORD, settings, now=T0).token
    reset_password(db_session, cashier.id, "new-pass-123")
    with pytest.raises(SessionInvalidError):
        authenticate(db_session, token, settings, now=T0 + timedelta(seconds=10))
    with pytest.raises(InvalidCredentialsError):
        login(db_session, "cashier", PASSWORD, settings, now=T0 + timedelta(seconds=20))
    result = login(db_session, "cashier", "new-pass-123", settings, now=T0 + timedelta(seconds=30))
    assert result.context.must_change_password is True


def test_owner_is_unique_and_cannot_be_disabled_or_demoted(
    db_session: Session, settings: Settings
) -> None:
    owner_id = _owner(db_session)
    with pytest.raises(InvalidInputError):
        update_user(db_session, owner_id, is_active=False)
    with pytest.raises(InvalidInputError):
        update_user(db_session, owner_id, role_name="Cashier")
    with pytest.raises(InvalidInputError):
        create_user(
            db_session,
            username="owner2",
            full_name="Second Owner",
            password=PASSWORD,
            role_name="Owner",
        )
    cashier = create_user(
        db_session,
        username="cashier",
        full_name="Cashier",
        password=PASSWORD,
        role_name="Cashier",
    )
    with pytest.raises(InvalidInputError):
        update_user(db_session, cashier.id, role_name="Owner")


def test_role_permissions_update_and_owner_guard(db_session: Session) -> None:
    _owner(db_session)
    roles = {item.role.name: item for item in list_roles(db_session)}
    assert set(roles) == set(DEFAULT_ROLES)
    owner_role = roles["Owner"]
    cashier_role = roles["Cashier"]
    without_admin = sorted(owner_role.permissions - {PERM_ADMINISTER})
    with pytest.raises(InvalidInputError):
        set_role_permissions(db_session, owner_role.role.id, without_admin)
    with pytest.raises(InvalidInputError):
        set_role_permissions(db_session, cashier_role.role.id, ["not.a.real.code"])
    updated = set_role_permissions(
        db_session,
        cashier_role.role.id,
        [PERM_BILL_SALES, PERM_DISCOUNT_ABOVE_LIMIT],
    )
    assert updated.permissions == frozenset({PERM_BILL_SALES, PERM_DISCOUNT_ABOVE_LIMIT})
