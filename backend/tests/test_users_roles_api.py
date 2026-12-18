from fastapi.testclient import TestClient

from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

CASHIER_PASS = "cashier-pass-1"


def _create_cashier(client: TestClient, owner_token: str) -> str:
    response = client.post(
        "/users",
        json={
            "username": "cashier",
            "full_name": "Counter Cashier",
            "password": CASHIER_PASS,
            "role": "Cashier",
        },
        headers=auth_headers(owner_token),
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def test_user_management_endpoints(client: TestClient) -> None:
    setup_owner(client)
    owner_token = login_json(client, "owner", OWNER_PASS)["token"]
    cashier_id = _create_cashier(client, owner_token)
    duplicate = client.post(
        "/users",
        json={
            "username": "CASHIER",
            "full_name": "Copy",
            "password": CASHIER_PASS,
            "role": "Cashier",
        },
        headers=auth_headers(owner_token),
    )
    assert duplicate.status_code == 409
    listed = client.get("/users", headers=auth_headers(owner_token))
    assert listed.status_code == 200
    users = listed.json()
    assert len(users) == 2
    assert all("password_hash" not in item for item in users)

    cashier_token = login_json(client, "cashier", CASHIER_PASS)["token"]
    assert client.get("/users", headers=auth_headers(cashier_token)).status_code == 403

    disabled = client.patch(
        f"/users/{cashier_id}",
        json={"is_active": False},
        headers=auth_headers(owner_token),
    )
    assert disabled.status_code == 200
    assert disabled.json()["is_active"] is False
    assert client.get("/auth/me", headers=auth_headers(cashier_token)).status_code == 401
    blocked = client.post("/auth/login", json={"username": "cashier", "password": CASHIER_PASS})
    assert blocked.status_code == 403

    enabled = client.patch(
        f"/users/{cashier_id}",
        json={"is_active": True},
        headers=auth_headers(owner_token),
    )
    assert enabled.status_code == 200
    cashier_token = login_json(client, "cashier", CASHIER_PASS)["token"]

    reset = client.post(
        f"/users/{cashier_id}/reset-password",
        json={"new_password": "fresh-pass-2"},
        headers=auth_headers(owner_token),
    )
    assert reset.status_code == 200
    assert reset.json()["must_change_password"] is True
    assert client.get("/auth/me", headers=auth_headers(cashier_token)).status_code == 401
    old = client.post("/auth/login", json={"username": "cashier", "password": CASHIER_PASS})
    assert old.status_code == 401
    new = client.post("/auth/login", json={"username": "cashier", "password": "fresh-pass-2"})
    assert new.status_code == 200


def test_owner_cannot_disable_self_without_another_owner(client: TestClient) -> None:
    setup_owner(client)
    owner = login_json(client, "owner", OWNER_PASS)
    owner_id = owner["user"]["id"]
    response = client.patch(
        f"/users/{owner_id}",
        json={"is_active": False},
        headers=auth_headers(owner["token"]),
    )
    assert response.status_code == 422


def test_role_endpoints(client: TestClient) -> None:
    setup_owner(client)
    owner_token = login_json(client, "owner", OWNER_PASS)["token"]
    _create_cashier(client, owner_token)
    roles_response = client.get("/roles", headers=auth_headers(owner_token))
    assert roles_response.status_code == 200
    roles = {role["name"]: role for role in roles_response.json()}
    assert set(roles) == {"Owner", "Manager", "Pharmacist", "Cashier", "Inventory"}

    cashier_role = roles["Cashier"]
    new_permissions = [*cashier_role["permissions"], "sales.discount_above_limit"]
    updated = client.put(
        f"/roles/{cashier_role['id']}/permissions",
        json={"permissions": new_permissions},
        headers=auth_headers(owner_token),
    )
    assert updated.status_code == 200
    assert "sales.discount_above_limit" in updated.json()["permissions"]

    cashier_token = login_json(client, "cashier", CASHIER_PASS)["token"]
    me = client.get("/auth/me", headers=auth_headers(cashier_token))
    assert "sales.discount_above_limit" in me.json()["permissions"]
    assert client.get("/roles", headers=auth_headers(cashier_token)).status_code == 403
    forbidden_update = client.put(
        f"/roles/{cashier_role['id']}/permissions",
        json={"permissions": ["sales.bill"]},
        headers=auth_headers(cashier_token),
    )
    assert forbidden_update.status_code == 403

    owner_role = roles["Owner"]
    owner_without_admin = [
        code for code in owner_role["permissions"] if code != "admin.users_licence_restore"
    ]
    guard = client.put(
        f"/roles/{owner_role['id']}/permissions",
        json={"permissions": owner_without_admin},
        headers=auth_headers(owner_token),
    )
    assert guard.status_code == 422
