from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy.orm import Session

from app.common.signing import encode_signed_json
from app.config import Settings
from app.licensing.certificates import CertificateError, verify_certificates
from app.licensing.identity import create_identity, load_or_create_identity
from app.licensing.state import trial_status


def test_identity_creation_and_loading(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.licensing.identity as identity

    monkeypatch.setattr(identity, "protect_key", lambda data: b"wrapped:" + data)
    monkeypatch.setattr(identity, "unprotect_key", lambda blob: blob.removeprefix(b"wrapped:"))

    device_id, private_key = create_identity(tmp_path)
    loaded_id, loaded_key = load_or_create_identity(tmp_path)

    assert loaded_id == device_id
    assert loaded_key.public_key().public_bytes_raw() == private_key.public_key().public_bytes_raw()


def test_identity_refuses_to_replace_existing_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.licensing.identity as identity

    monkeypatch.setattr(identity, "protect_key", lambda data: b"wrapped:" + data)
    monkeypatch.setattr(identity, "unprotect_key", lambda blob: blob.removeprefix(b"wrapped:"))
    create_identity(tmp_path)

    with pytest.raises(identity.DamagedIdentityError):
        create_identity(tmp_path)


def test_certificate_verification_accepts_matching_bindings(tmp_path: Path) -> None:
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes_raw().hex()
    settings = Settings(
        licensing_public_key_hex=public_key,
        data_dir=tmp_path,
        licensing_development=True,
    )
    now = datetime.now(UTC)
    fingerprint = "12" * 32
    licence_payload = {
        "version": 2,
        "kid": "test-1",
        "licence_id": "licence-1",
        "customer_id": "customer-1",
        "customer_name": "Test Pharmacy",
        "status": "active",
        "issued_at": now.isoformat(),
        "expires_at": (now + timedelta(days=30)).isoformat(),
        "max_devices": 5,
        "offline_grace_days": 7,
    }
    device_payload = {
        "version": 1,
        "kid": "test-1",
        "licence_id": "licence-1",
        "device_id": "device-1",
        "fingerprint_hash": fingerprint,
        "public_key": "34" * 32,
        "issued_at": now.isoformat(),
        "not_after": (now + timedelta(days=37)).isoformat(),
        "status": "active",
    }
    licence_token = encode_signed_json(
        licence_payload,
        private_key.private_bytes_raw().hex(),
        "MDL2",
    )
    device_token = encode_signed_json(
        device_payload,
        private_key.private_bytes_raw().hex(),
        "MDD1",
    )

    verified = verify_certificates(
        licence_token,
        device_token,
        settings=settings,
        device_id="device-1",
        fingerprint_hash=fingerprint,
    )
    assert verified.licence.licence_id == "licence-1"


def test_tampered_certificate_is_rejected(tmp_path: Path) -> None:
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes_raw().hex()
    settings = Settings(licensing_public_key_hex=public_key, data_dir=tmp_path)

    with pytest.raises(CertificateError):
        verify_certificates(
            "MDL2.invalid.invalid",
            "MDD1.invalid.invalid",
            settings=settings,
            device_id="device-1",
            fingerprint_hash="12" * 32,
        )


def test_trial_and_expiry(db_session: Session) -> None:
    now = datetime.now(UTC)
    status = trial_status(db_session, 30, now=now)
    assert status.state == "trial"
    assert status.read_only is False

    expired = trial_status(db_session, -1, now=now)
    assert expired.state == "trial_expired"
    assert expired.read_only is True
