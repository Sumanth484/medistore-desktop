import uuid
from typing import Any, cast

from fastapi.testclient import TestClient

from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

MANAGER_PASS = "manager-pass-1"
CASHIER_PASS = "cashier-pass-1"
INVENTORY_PASS = "inventory-pass-1"


def _owner_token(client: TestClient) -> str:
    setup_owner(client)
    return str(login_json(client, "owner", OWNER_PASS)["token"])


def _create_user(client: TestClient, token: str, username: str, role: str, password: str) -> None:
    response = client.post(
        "/users",
        json={
            "username": username,
            "full_name": username.title(),
            "password": password,
            "role": role,
        },
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text


def _seed_product(client: TestClient, token: str) -> dict[str, Any]:
    headers = auth_headers(token)
    rate = client.post(
        "/catalogue/tax-rates",
        json={"name": "GST 12%", "rate_basis_points": 1200, "effective_from": "2020-01-01"},
        headers=headers,
    )
    assert rate.status_code == 201, rate.text
    manufacturer = client.post("/catalogue/manufacturers", json={"name": "Cipla"}, headers=headers)
    salt = client.post("/catalogue/salts", json={"name": "Paracetamol"}, headers=headers)
    product = client.post(
        "/catalogue/products",
        json={
            "name": "Dolo 650",
            "product_type": "medicine",
            "manufacturer_id": manufacturer.json()["id"],
            "base_unit": "tablet",
            "hsn_code": "30049099",
            "schedule": "H",
            "gst_rate_basis_points": 1200,
            "salts": [{"salt_id": salt.json()["id"], "strength": "650 mg"}],
            "pack_units": [{"name": "strip", "factor": 10}],
        },
        headers=headers,
    )
    assert product.status_code == 201, product.text
    result = product.json()
    return cast(dict[str, Any], result)


def _batch_payload(product_id: str, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "product_id": product_id,
        "batch_no": "B-1",
        "expiry_date": "2027-06-30",
        "mrp_paise": 3000,
        "purchase_rate_paise": 1800,
        "opening_qty_base": 50,
    }
    payload.update(overrides)
    return payload


def test_stock_api_flow(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    product = _seed_product(client, token)
    created = client.post("/stock/batches", json=_batch_payload(product["id"]), headers=headers)
    assert created.status_code == 201, created.text
    batch = created.json()
    assert batch["product_name"] == "Dolo 650"
    assert batch["qty_on_hand"] == 50
    assert batch["mrp_paise"] == 3000

    duplicate = client.post(
        "/stock/batches", json=_batch_payload(product["id"], batch_no="b-1"), headers=headers
    )
    assert duplicate.status_code == 422
    bad_mrp = client.post(
        "/stock/batches",
        json=_batch_payload(product["id"], batch_no="B-2", mrp_paise=0),
        headers=headers,
    )
    assert bad_mrp.status_code == 422
    unknown_product = client.post(
        "/stock/batches",
        json=_batch_payload(str(uuid.uuid4()), batch_no="B-3"),
        headers=headers,
    )
    assert unknown_product.status_code == 404

    listed = client.get(
        "/stock/batches",
        params={"product_id": product["id"], "in_stock_only": "true"},
        headers=headers,
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [batch["id"]]
    fetched = client.get(f"/stock/batches/{batch['id']}", headers=headers)
    assert fetched.status_code == 200
    assert client.get(f"/stock/batches/{uuid.uuid4()}", headers=headers).status_code == 404

    patched = client.patch(
        f"/stock/batches/{batch['id']}", json={"mrp_paise": 3500}, headers=headers
    )
    assert patched.status_code == 200
    assert patched.json()["mrp_paise"] == 3500
    assert patched.json()["qty_on_hand"] == 50

    adjusted = client.post(
        "/stock/adjustments",
        json={"batch_id": batch["id"], "quantity_delta": -5, "reason": "Damaged strip"},
        headers=headers,
    )
    assert adjusted.status_code == 201, adjusted.text
    entry = adjusted.json()
    assert entry["movement_type"] == "adjustment_out"
    assert entry["balance_after"] == 45
    assert entry["batch_no"] == "B-1"
    assert entry["product_name"] == "Dolo 650"
    too_much = client.post(
        "/stock/adjustments",
        json={"batch_id": batch["id"], "quantity_delta": -100, "reason": "Too much"},
        headers=headers,
    )
    assert too_much.status_code == 422
    blank_reason = client.post(
        "/stock/adjustments",
        json={"batch_id": batch["id"], "quantity_delta": 1, "reason": "   "},
        headers=headers,
    )
    assert blank_reason.status_code == 422

    ledger = client.get("/stock/ledger", params={"batch_id": batch["id"]}, headers=headers)
    assert ledger.status_code == 200
    assert [item["movement_type"] for item in ledger.json()] == [
        "adjustment_out",
        "opening",
    ]

    verify = client.get("/audit/verify", headers=headers)
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    entries = client.get("/audit", params={"limit": 200}, headers=headers).json()
    actions = {item["action"] for item in entries}
    assert {"batch.created", "batch.updated", "stock.adjusted"} <= actions


def test_stock_permissions(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    product = _seed_product(client, token)
    _create_user(client, token, "manager", "Manager", MANAGER_PASS)
    _create_user(client, token, "cashier", "Cashier", CASHIER_PASS)
    _create_user(client, token, "stockist", "Inventory", INVENTORY_PASS)
    manager_token = login_json(client, "manager", MANAGER_PASS)["token"]
    cashier_token = login_json(client, "cashier", CASHIER_PASS)["token"]
    inventory_token = login_json(client, "stockist", INVENTORY_PASS)["token"]
    batch = client.post(
        "/stock/batches", json=_batch_payload(product["id"]), headers=headers
    ).json()

    assert client.get("/stock/batches").status_code == 401
    assert client.get("/stock/batches", headers=auth_headers(cashier_token)).status_code == 200
    assert client.get("/stock/ledger", headers=auth_headers(cashier_token)).status_code == 200
    assert (
        client.post(
            "/stock/batches",
            json=_batch_payload(product["id"], batch_no="B-C"),
            headers=auth_headers(cashier_token),
        ).status_code
        == 403
    )
    inventory_opening = client.post(
        "/stock/batches",
        json=_batch_payload(product["id"], batch_no="B-I1", opening_qty_base=10),
        headers=auth_headers(inventory_token),
    )
    assert inventory_opening.status_code == 403
    inventory_new = client.post(
        "/stock/batches",
        json=_batch_payload(product["id"], batch_no="B-I2", opening_qty_base=0),
        headers=auth_headers(inventory_token),
    )
    assert inventory_new.status_code == 201, inventory_new.text
    assert inventory_new.json()["qty_on_hand"] == 0
    inventory_adjust = client.post(
        "/stock/adjustments",
        json={"batch_id": batch["id"], "quantity_delta": -1, "reason": "Count"},
        headers=auth_headers(inventory_token),
    )
    assert inventory_adjust.status_code == 403
    manager_adjust = client.post(
        "/stock/adjustments",
        json={"batch_id": batch["id"], "quantity_delta": -1, "reason": "Count"},
        headers=auth_headers(manager_token),
    )
    assert manager_adjust.status_code == 201
    assert (
        client.patch(
            f"/stock/batches/{batch['id']}",
            json={"mrp_paise": 3200},
            headers=auth_headers(cashier_token),
        ).status_code
        == 403
    )
