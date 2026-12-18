import json
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_ACCOUNT_LOCKED,
    ACTION_LOGIN,
    ACTION_LOGIN_FAILED,
    ACTION_LOGOUT,
    ACTION_OWNER_CREATED,
    ACTION_PASSWORD_RESET,
    ACTION_ROLE_PERMISSIONS_UPDATED,
    ACTION_SESSION_UNLOCKED,
    ACTION_USER_CREATED,
    ACTION_USER_UNLOCKED,
    ACTION_USER_UPDATED,
    GENESIS_HASH,
    Actor,
    append_audit_entry,
    latest_audit_hash,
    list_audit_entries,
    verify_audit_chain,
)
from app.config import Settings
from app.db.engine import create_db_engine
from app.db.migrate import upgrade_to_head
from app.db.models import AuditLog
from app.db.transaction import immediate_transaction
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
from app.domain.errors import InvalidCredentialsError
from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

T0 = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)
PASSWORD = "strong-pass-1"


def test_empty_chain_and_append_links(db_session: Session) -> None:
    check = verify_audit_chain(db_session)
    assert check.valid is True
    assert check.entries == 0
    assert check.head_hash == GENESIS_HASH
    assert latest_audit_hash(db_session) == GENESIS_HASH
    with immediate_transaction(db_session):
        first = append_audit_entry(
            db_session,
            action="test.first",
            actor=Actor(user_id=None, username="tester"),
            summary="First entry",
            detail={"b": 2, "a": 1},
            now=T0,
        )
    with immediate_transaction(db_session):
        second = append_audit_entry(
            db_session,
            action="test.second",
            summary="Second entry",
            now=T0 + timedelta(seconds=1),
        )
    assert first.seq == 1
    assert first.prev_hash == GENESIS_HASH
    assert len(first.entry_hash) == 64
    assert second.seq == 2
    assert second.prev_hash == first.entry_hash
    assert first.detail == '{"a":1,"b":2}'
    check = verify_audit_chain(db_session)
    assert check.valid is True
    assert check.entries == 2
    assert check.head_hash == second.entry_hash
    assert latest_audit_hash(db_session) == second.entry_hash


def test_tampering_breaks_the_chain(db_session: Session) -> None:
    with immediate_transaction(db_session):
        for index in range(3):
            append_audit_entry(db_session, action="test.entry", summary=f"Entry {index}", now=T0)
    assert verify_audit_chain(db_session).valid is True
    with immediate_transaction(db_session):
        db_session.execute(
            update(AuditLog).where(AuditLog.seq == 2).values(summary="Edited summary")
        )
    check = verify_audit_chain(db_session)
    assert check.valid is False
    assert check.broken_at_seq == 2
    assert check.entries == 3


def test_removed_entry_breaks_the_chain(db_session: Session) -> None:
    with immediate_transaction(db_session):
        for index in range(3):
            append_audit_entry(db_session, action="test.entry", summary=f"Entry {index}", now=T0)
    with immediate_transaction(db_session):
        middle = db_session.get(AuditLog, 2)
        assert middle is not None
        db_session.delete(middle)
    check = verify_audit_chain(db_session)
    assert check.valid is False
    assert check.broken_at_seq == 3


def test_login_failures_lockout_and_success_are_audited(
    db_session: Session, settings: Settings
) -> None:
    create_first_owner(db_session, "owner", "Shop Owner", PASSWORD)
    for _ in range(settings.max_failed_login_attempts):
        with pytest.raises(InvalidCredentialsError):
            login(db_session, "owner", "wrong-pass", settings, now=T0)
    entries = list(reversed(list_audit_entries(db_session, limit=100)))
    actions = [entry.action for entry in entries]
    assert actions.count(ACTION_LOGIN_FAILED) == settings.max_failed_login_attempts
    assert actions.count(ACTION_ACCOUNT_LOCKED) == 1
    failed_entry = next(entry for entry in entries if entry.action == ACTION_LOGIN_FAILED)
    assert failed_entry.detail is not None
    assert "wrong-pass" not in failed_entry.detail
    assert "failed_attempts" in failed_entry.detail
    blocked_entry = next(entry for entry in entries if entry.action == ACTION_ACCOUNT_LOCKED)
    assert blocked_entry.user_id is not None
    unlock_user(db_session, blocked_entry.user_id, actor=Actor(blocked_entry.user_id, "owner"))
    login(db_session, "owner", PASSWORD, settings, now=T0 + timedelta(minutes=1))
    actions = [entry.action for entry in list(reversed(list_audit_entries(db_session, limit=100)))]
    assert actions[-1] == ACTION_LOGIN
    assert verify_audit_chain(db_session).valid is True


def test_admin_actions_are_audited(db_session: Session, settings: Settings) -> None:
    owner = create_first_owner(db_session, "owner", "Shop Owner", PASSWORD)
    actor = Actor(user_id=owner.id, username=owner.username)
    cashier = create_user(
        db_session,
        username="cashier",
        full_name="Counter Cashier",
        password=PASSWORD,
        role_name="Cashier",
        actor=actor,
    )
    update_user(db_session, cashier.id, full_name="Renamed Cashier", actor=actor)
    reset_password(db_session, cashier.id, "new-pass-123", actor=actor)
    unlock_user(db_session, cashier.id, actor=actor)
    roles = {item.role.name: item for item in list_roles(db_session)}
    set_role_permissions(
        db_session,
        roles["Cashier"].role.id,
        ["sales.bill", "sales.discount_above_limit"],
        actor=actor,
    )
    entries = list(reversed(list_audit_entries(db_session, limit=100)))
    assert [entry.action for entry in entries] == [
        ACTION_OWNER_CREATED,
        ACTION_USER_CREATED,
        ACTION_USER_UPDATED,
        ACTION_PASSWORD_RESET,
        ACTION_USER_UNLOCKED,
        ACTION_ROLE_PERMISSIONS_UPDATED,
    ]
    assert entries[0].user_id == owner.id
    assert entries[2].detail is not None and "Renamed Cashier" in entries[2].detail
    all_text = json.dumps([(entry.summary, entry.detail) for entry in entries])
    assert PASSWORD not in all_text
    assert "new-pass-123" not in all_text
    check = verify_audit_chain(db_session)
    assert check.valid is True
    assert check.entries == 6

    token = login(db_session, "owner", PASSWORD, settings, now=T0).token
    context = authenticate(db_session, token, settings, now=T0 + timedelta(seconds=1))
    assert context.username == "owner"


def test_unlock_and_logout_are_audited(db_session: Session, settings: Settings) -> None:
    create_first_owner(db_session, "owner", "Shop Owner", PASSWORD)
    token = login(db_session, "owner", PASSWORD, settings, now=T0).token
    locked_at = T0 + timedelta(minutes=10)
    unlock_session(db_session, token, PASSWORD, settings, now=locked_at)
    logout(db_session, token, now=locked_at + timedelta(seconds=5))
    actions = [entry.action for entry in list(reversed(list_audit_entries(db_session)))]
    assert ACTION_SESSION_UNLOCKED in actions
    assert actions[-1] == ACTION_LOGOUT
    assert verify_audit_chain(db_session).valid is True


def test_concurrent_appends_keep_chain_valid(settings: Settings) -> None:
    upgrade_to_head(settings)
    engine = create_db_engine(settings)
    sequences: list[int] = []
    errors: list[BaseException] = []

    def worker(label: str) -> None:
        try:
            with Session(engine) as session, immediate_transaction(session):
                time.sleep(0.1)
                entry = append_audit_entry(
                    session,
                    action="test.concurrent",
                    actor=Actor(user_id=None, username=label),
                    summary=f"Entry from thread {label}",
                )
                sequences.append(entry.seq)
        except BaseException as exc:
            errors.append(exc)

    try:
        threads = [threading.Thread(target=worker, args=(f"t{index}",)) for index in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        with Session(engine) as check_session:
            check = verify_audit_chain(check_session)
    finally:
        engine.dispose()
    assert errors == []
    assert sorted(sequences) == [1, 2, 3]
    assert check.valid is True
    assert check.entries == 3


def test_audit_endpoints_and_auth_actions(client: TestClient) -> None:
    setup_owner(client)
    owner_token = login_json(client, "owner", OWNER_PASS)["token"]
    created = client.post(
        "/users",
        json={
            "username": "cashier",
            "full_name": "Counter Cashier",
            "password": "cashier-pass-1",
            "role": "Cashier",
        },
        headers=auth_headers(owner_token),
    )
    assert created.status_code == 201
    bad = client.post("/auth/login", json={"username": "owner", "password": "wrong-pass"})
    assert bad.status_code == 401

    verify = client.get("/audit/verify", headers=auth_headers(owner_token))
    assert verify.status_code == 200
    body = verify.json()
    assert body["valid"] is True
    assert body["entries"] == 4
    assert body["broken_at_seq"] is None
    assert len(body["head_hash"]) == 64

    listed = client.get("/audit", params={"limit": 10}, headers=auth_headers(owner_token))
    assert listed.status_code == 200
    entries = listed.json()
    assert [entry["seq"] for entry in entries] == [4, 3, 2, 1]
    assert entries[0]["action"] == ACTION_LOGIN_FAILED
    assert entries[1]["action"] == ACTION_USER_CREATED
    assert entries[2]["action"] == ACTION_LOGIN
    assert entries[3]["action"] == ACTION_OWNER_CREATED
    assert all("wrong-pass" not in json.dumps(entry) for entry in entries)

    cashier_token = login_json(client, "cashier", "cashier-pass-1")["token"]
    assert client.get("/audit/verify", headers=auth_headers(cashier_token)).status_code == 403
    assert client.get("/audit", headers=auth_headers(cashier_token)).status_code == 403
