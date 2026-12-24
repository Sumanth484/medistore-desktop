from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select

from app.common.signing import license_request_message
from app.config import Settings
from app.db.models import ActivationKey, AdminAuditLog, Device
from app.domain.admin_auth import AdminContext, authenticate, login
from app.domain.devices import ActivationInput, activate_device
from app.domain.errors import AuthError, ConflictError, PermissionDeniedError
from app.domain.licences import create_licence, renew_licence, rotate_key


def activation_input(
    activation_key: str,
    *,
    device_id: str | None = None,
    fingerprint: str | None = None,
    now: datetime | None = None,
) -> ActivationInput:
    current = now or datetime.now(UTC)
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes_raw().hex()
    payload = {
        "activation_key": activation_key,
        "device_id": device_id or str(uuid.uuid4()),
        "fingerprint_hash": fingerprint or "ab" * 32,
        "public_key": public_key,
        "display_name": "Test Windows PC",
        "os_version": "Windows 11",
        "app_version": "0.1.0",
        "request_timestamp": current.isoformat().replace("+00:00", "Z"),
    }
    signature = private_key.sign(license_request_message(payload)).hex()
    return ActivationInput(request_signature=signature, **payload)


def test_admin_login_lockout(session, settings: Settings) -> None:
    from app.domain.admin_auth import create_admin

    create_admin(
        session,
        username="lockedadmin",
        password="valid-password-123",
        full_name="Locked Admin",
    )
    for _ in range(settings.max_failed_login_attempts):
        with pytest.raises(AuthError):
            login(
                session,
                username="lockedadmin",
                password="wrong-password",
                settings=settings,
            )
    with pytest.raises(Exception) as exc:
        login(
            session,
            username="lockedadmin",
            password="valid-password-123",
            settings=settings,
        )
    assert exc.value.code == "account_locked"


def test_login_session_authenticate_and_logout(session, settings: Settings) -> None:
    from app.domain.admin_auth import create_admin, logout

    admin = create_admin(
        session,
        username="sessionadmin",
        password="valid-password-123",
        full_name="Session Admin",
    )
    result = login(
        session,
        username="sessionadmin",
        password="valid-password-123",
        settings=settings,
    )
    context = authenticate(session, result.token)
    assert context.admin_id == admin.id
    logout(session, result.token)
    with pytest.raises(AuthError):
        authenticate(session, result.token)


def test_valid_activation_and_certificate(
    session,
    settings: Settings,
    admin: AdminContext,
    customer,
) -> None:
    created = create_licence(
        session,
        admin=admin,
        customer_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=30),
    )
    session.commit()
    payload = activation_input(created.activation_key)
    result = activate_device(session, settings, payload)

    assert result.status == "active"
    assert result.licence_certificate.startswith("MDL2.")
    assert result.device_certificate.startswith("MDD1.")
    stored = session.query(Device).filter(Device.device_id == payload.device_id).one()
    assert stored.status == "active"
    assert stored.public_key == payload.public_key


def test_invalid_and_rotated_activation_key(
    session,
    settings: Settings,
    admin: AdminContext,
    customer,
) -> None:
    created = create_licence(
        session,
        admin=admin,
        customer_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=30),
    )
    session.commit()
    old_key = created.activation_key
    with pytest.raises(AuthError):
        activate_device(session, settings, activation_input("NOT-A-VALID-KEY"))

    rotate_key(session, admin=admin, licence_id=created.licence.id)
    with pytest.raises(AuthError):
        activate_device(session, settings, activation_input(old_key))


def test_device_limit_creates_pending_request(
    session,
    settings: Settings,
    admin: AdminContext,
    customer,
) -> None:
    created = create_licence(
        session,
        admin=admin,
        customer_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=30),
        max_devices=5,
    )
    session.commit()
    for index in range(5):
        fingerprint = f"{index:02d}".ljust(64, "0")[-64:]
        payload = activation_input(created.activation_key, fingerprint=fingerprint)
        activate_device(session, settings, payload)

    pending_payload = activation_input(created.activation_key, fingerprint="cd" * 32)
    with pytest.raises(ConflictError) as exc:
        activate_device(session, settings, pending_payload)
    assert exc.value.code == "device_limit_reached"
    pending = session.query(Device).filter(Device.device_id == pending_payload.device_id).one()
    assert pending.status == "pending"


def test_duplicate_fingerprint_rejects_new_device_id(
    session,
    settings: Settings,
    admin: AdminContext,
    customer,
) -> None:
    created = create_licence(
        session,
        admin=admin,
        customer_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=30),
    )
    session.commit()
    fingerprint = "12" * 32
    first = activation_input(created.activation_key, fingerprint=fingerprint)
    activate_device(session, settings, first)

    duplicate = activation_input(created.activation_key, fingerprint=fingerprint)
    with pytest.raises(ConflictError) as exc:
        activate_device(session, settings, duplicate)
    assert exc.value.code == "duplicate_fingerprint"


def test_suspended_and_revoked_licence_reject_activation(
    session,
    settings: Settings,
    admin: AdminContext,
    customer,
) -> None:
    created = create_licence(
        session,
        admin=admin,
        customer_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=30),
    )
    session.commit()
    from app.domain.licences import revoke_licence, suspend_licence

    suspend_licence(session, admin=admin, licence_id=created.licence.id)
    with pytest.raises(PermissionDeniedError) as suspended:
        activate_device(session, settings, activation_input(created.activation_key))
    assert suspended.value.code == "licence_suspended"

    revoke_licence(session, admin=admin, licence_id=created.licence.id)
    with pytest.raises(PermissionDeniedError) as revoked:
        activate_device(session, settings, activation_input(created.activation_key))
    assert revoked.value.code == "licence_revoked"


def test_replacement_approval_moves_slot(
    session,
    settings: Settings,
    admin: AdminContext,
    customer,
) -> None:
    from app.domain.devices import approve_replacement

    created = create_licence(
        session,
        admin=admin,
        customer_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=30),
        max_devices=1,
    )
    session.commit()
    active_payload = activation_input(created.activation_key, fingerprint="aa" * 32)
    activate_device(session, settings, active_payload)
    pending_payload = activation_input(created.activation_key, fingerprint="bb" * 32)
    with pytest.raises(ConflictError):
        activate_device(session, settings, pending_payload)

    active = session.query(Device).filter(Device.device_id == active_payload.device_id).one()
    pending = session.query(Device).filter(Device.device_id == pending_payload.device_id).one()
    session.commit()
    approved = approve_replacement(
        session,
        admin=admin,
        device_row_id=pending.id,
        replace_device_id=active.id,
    )

    assert approved.status == "active"
    assert active.status == "replaced"


def test_renewal_and_key_rotation_store_no_clear_key(
    session,
    settings: Settings,
    admin: AdminContext,
    customer,
) -> None:
    created = create_licence(
        session,
        admin=admin,
        customer_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=10),
    )
    session.commit()
    old_expiry = created.licence.expires_at
    renewed = renew_licence(
        session,
        admin=admin,
        licence_id=created.licence.id,
        days=30,
    )
    assert renewed.expires_at >= old_expiry

    rotated = rotate_key(session, admin=admin, licence_id=created.licence.id)
    key_row = session.scalar(select(ActivationKey).where(ActivationKey.key_hash != ""))
    assert key_row is not None
    assert rotated.activation_key not in key_row.key_hash

    audit_count = session.query(AdminAuditLog).count()
    assert audit_count >= 3
