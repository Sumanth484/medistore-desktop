from __future__ import annotations

import tempfile
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pgserver
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.db.base import Base
from app.db.models import Customer, Licence
from app.domain.admin_auth import AdminContext, create_admin


@pytest.fixture(scope="session")
def postgres_engine() -> Iterator[Engine]:
    root = Path(tempfile.mkdtemp(prefix="medistore-licensing-"))
    pgdata = root / "pgdata"
    server = pgserver.get_server(pgdata, cleanup_mode="delete")
    server.ensure_postgres_running()
    uri = server.get_uri().replace("postgresql://", "postgresql+psycopg://")
    engine = create_engine(uri, pool_pre_ping=True, future=True)
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()
        server.cleanup()


@pytest.fixture
def session(postgres_engine: Engine) -> Iterator[Session]:
    Base.metadata.drop_all(postgres_engine)
    Base.metadata.create_all(postgres_engine)
    factory = sessionmaker(bind=postgres_engine, expire_on_commit=False, future=True)
    with factory() as db_session:
        yield db_session


@pytest.fixture
def signing_private_key() -> str:
    return Ed25519PrivateKey.generate().private_bytes_raw().hex()


@pytest.fixture
def settings(signing_private_key: str) -> Settings:
    return Settings(
        signing_key_hex=signing_private_key,
        signing_kid="test-1",
        max_failed_login_attempts=3,
        account_lock_minutes=15,
        admin_session_hours=12,
    )


@pytest.fixture
def admin(session: Session) -> AdminContext:
    user = create_admin(
        session,
        username="testadmin",
        password="test-password-123",
        full_name="Test Administrator",
    )
    return AdminContext(
        admin_id=user.id,
        username=user.username,
        full_name=user.full_name,
        session_id=uuid.uuid4(),
    )


@pytest.fixture
def customer(session: Session) -> Customer:
    now = datetime.now(UTC)
    item = Customer(
        name="Test Pharmacy",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    session.add(item)
    session.commit()
    return item


@pytest.fixture
def licence(session: Session, customer: Customer) -> Licence:
    now = datetime.now(UTC)
    item = Licence(
        customer_id=customer.id,
        status="active",
        issued_at=now,
        expires_at=now + timedelta(days=365),
        max_devices=5,
        offline_grace_days=7,
        created_at=now,
        updated_at=now,
    )
    session.add(item)
    session.commit()
    return item
