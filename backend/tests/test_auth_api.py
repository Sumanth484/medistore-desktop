from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.clock import utc_now
from app.config import Settings
from app.db.models import UserSession
from app.main import create_app

OWNER_PASS = "owner-pass-1"


def setup_owner(client: TestClient) -> None:
    response = client.post(
        "/setup/owner",
        json={"username": "owner", "full_name": "Shop Owner", "password": OWNER_PASS},
    )
    assert response.status_code == 201, response.text


def login_json(client: TestClient, username: str, password: str) -> dict[str, Any]:
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return dict(response.json())


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_setup_owner_login_me_and_logout(client: TestClient) -> None:
    setup_owner(client)
    again = client.post(
        "/setup/owner",
        json={"username": "owner2", "full_name": "Other", "password": OWNER_PASS},
    )
    assert again.status_code == 409
    logged_in = login_json(client, "owner", OWNER_PASS)
    assert logged_in["user"]["role"] == "Owner"
    assert "admin.users_licence_restore" in logged_in["user"]["permissions"]
    assert logged_in["expires_at"]
    token = logged_in["token"]
    me = client.get("/auth/me", headers=auth_headers(token))
    assert me.status_code == 200
    assert me.json()["username"] == "owner"
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/logout", headers=auth_headers(token)).status_code == 204
    assert client.get("/auth/me", headers=auth_headers(token)).status_code == 401


def test_wrong_password_lockout_and_owner_unlock(client: TestClient) -> None:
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
    assert created.status_code == 201, created.text
    cashier_id = created.json()["id"]
    for _ in range(5):
        bad = client.post("/auth/login", json={"username": "cashier", "password": "wrong-pass"})
        assert bad.status_code == 401
    locked = client.post("/auth/login", json={"username": "cashier", "password": "cashier-pass-1"})
    assert locked.status_code == 423
    unlocked = client.post(f"/users/{cashier_id}/unlock", headers=auth_headers(owner_token))
    assert unlocked.status_code == 200
    assert unlocked.json()["locked_until"] is None
    ok = client.post("/auth/login", json={"username": "cashier", "password": "cashier-pass-1"})
    assert ok.status_code == 200


def test_idle_lock_and_unlock_endpoint(settings: Settings) -> None:
    app = create_app(settings)
    with TestClient(app) as client:
        setup_owner(client)
        token = login_json(client, "owner", OWNER_PASS)["token"]
        with Session(app.state.engine) as db:
            for item in db.scalars(select(UserSession)).all():
                item.last_seen_at = utc_now() - timedelta(minutes=10)
            db.commit()
        locked = client.get("/auth/me", headers=auth_headers(token))
        assert locked.status_code == 423
        wrong = client.post(
            "/auth/unlock", json={"password": "wrong-pass"}, headers=auth_headers(token)
        )
        assert wrong.status_code == 401
        unlocked = client.post(
            "/auth/unlock", json={"password": OWNER_PASS}, headers=auth_headers(token)
        )
        assert unlocked.status_code == 200
        assert client.get("/auth/me", headers=auth_headers(token)).status_code == 200
