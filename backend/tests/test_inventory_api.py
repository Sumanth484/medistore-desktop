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
    product = client.post(
        "/catalogue/products",
        json={
            "name": "Bandage Roll",
            "product_type": "other",
            "base_unit": "piece",
            "hsn_code": "4015",
            "gst_rate_basis_points": 1200,
            "salts": [],
            "pack_units": [],
        },
        headers=headers,
    )
    assert product.status_code == 201, product.text
    return cast(dict[str, Any], product.json())


def _batch_payload(product_id: str, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "product_id": product_id,
        "batch_no": "B-1",
        "expiry_date": "2027-06-30",
        "mrp_paise": 3000,
        "purchase_rate_paise": 1800,
        "opening_qty_base": 20,
        "rack": "R1",
    }
    payload.update(overrides)
    return payload


def _sale_payload(
    request_key: str,
    product_id: str,
    *,
    batch_id: str | None = None,
    customer_name: str | None = None,
    customer_phone: str | None = None,
) -> dict[str, Any]:
    line: dict[str, Any] = {
        "product_id": product_id,
        "quantity_base": 1,
        "unit_price_paise": 3000,
        "discount_paise": 0,
    }
    if batch_id is not None:
        line["batch_id"] = batch_id
        line["batch_override_reason"] = "Test override"
    payload: dict[str, Any] = {
        "request_key": request_key,
        "sale_date": "2026-12-18",
        "lines": [line],
        "payments": [{"mode": "cash", "amount_paise": 3000}],
    }
    if customer_name is not None:
        payload["customer_name"] = customer_name
    if customer_phone is not None:
        payload["customer_phone"] = customer_phone
    return payload


def test_inventory_api_flow(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    product = _seed_product(client, token)
    _create_user(client, token, "manager", "Manager", MANAGER_PASS)
    _create_user(client, token, "stockist", "Inventory", INVENTORY_PASS)
    _create_user(client, token, "cashier", "Cashier", CASHIER_PASS)
    manager_headers = auth_headers(str(login_json(client, "manager", MANAGER_PASS)["token"]))
    inventory_headers = auth_headers(str(login_json(client, "stockist", INVENTORY_PASS)["token"]))
    cashier_headers = auth_headers(str(login_json(client, "cashier", CASHIER_PASS)["token"]))

    created = client.post("/stock/batches", json=_batch_payload(product["id"]), headers=headers)
    assert created.status_code == 201, created.text
    first = cast(dict[str, Any], created.json())
    assert first["rack"] == "R1"
    assert first["is_quarantined"] is False
    assert first["quarantine_reason"] is None
    second = client.post(
        "/stock/batches",
        json=_batch_payload(product["id"], batch_no="B-2", opening_qty_base=10),
        headers=headers,
    ).json()
    third = client.post(
        "/stock/batches",
        json=_batch_payload(product["id"], batch_no="B-3", opening_qty_base=5, rack="R2"),
        headers=headers,
    ).json()

    listed = client.get("/stock/batches", params={"rack": "r1"}, headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [first["id"], second["id"]]
    patched = client.patch(f"/stock/batches/{third['id']}", json={"rack": "R3"}, headers=headers)
    assert patched.status_code == 200
    assert patched.json()["rack"] == "R3"
    cleared = client.patch(f"/stock/batches/{third['id']}", json={"rack": None}, headers=headers)
    assert cleared.status_code == 200
    assert cleared.json()["rack"] is None
    restored = client.patch(f"/stock/batches/{third['id']}", json={"rack": "R2"}, headers=headers)
    assert restored.status_code == 200
    assert restored.json()["rack"] == "R2"

    adjusted = client.post(
        "/stock/adjustments",
        json={
            "batch_id": first["id"],
            "quantity_delta": -2,
            "reason": "Torn strip",
            "reason_code": "damage",
        },
        headers=manager_headers,
    )
    assert adjusted.status_code == 201, adjusted.text
    assert adjusted.json()["balance_after"] == 18
    bad_code = client.post(
        "/stock/adjustments",
        json={
            "batch_id": first["id"],
            "quantity_delta": -1,
            "reason": "Bad code",
            "reason_code": "unknown",
        },
        headers=manager_headers,
    )
    assert bad_code.status_code == 422
    over_limit = client.post(
        "/stock/adjustments",
        json={
            "batch_id": first["id"],
            "quantity_delta": 30,
            "reason": "Found extra stock",
            "reason_code": "count_correction",
        },
        headers=manager_headers,
    )
    assert over_limit.status_code == 403
    owner_large = client.post(
        "/stock/adjustments",
        json={
            "batch_id": first["id"],
            "quantity_delta": 30,
            "reason": "Found extra stock",
            "reason_code": "count_correction",
        },
        headers=headers,
    )
    assert owner_large.status_code == 201, owner_large.text
    assert owner_large.json()["balance_after"] == 48
    small = client.post(
        "/stock/adjustments",
        json={
            "batch_id": first["id"],
            "quantity_delta": -1,
            "reason": "Count fix",
            "reason_code": "count_correction",
        },
        headers=manager_headers,
    )
    assert small.status_code == 201
    assert small.json()["balance_after"] == 47

    quarantined = client.post(
        f"/stock/batches/{first['id']}/quarantine",
        json={"reason": "Suspected damage"},
        headers=manager_headers,
    )
    assert quarantined.status_code == 200, quarantined.text
    assert quarantined.json()["is_quarantined"] is True
    assert quarantined.json()["quarantine_reason"] == "Suspected damage"
    blocked_sale = client.post(
        "/sales/invoices",
        json=_sale_payload("inv-q-1", product["id"], batch_id=first["id"]),
        headers=manager_headers,
    )
    assert blocked_sale.status_code == 422
    assert "quarantined" in blocked_sale.text
    released = client.post(
        f"/stock/batches/{first['id']}/release", json={}, headers=manager_headers
    )
    assert released.status_code == 200
    assert released.json()["is_quarantined"] is False
    release_again = client.post(
        f"/stock/batches/{first['id']}/release", json={}, headers=manager_headers
    )
    assert release_again.status_code == 422

    assert client.get("/stock/counts").status_code == 401
    assert (
        client.post("/stock/counts", json={"rack": "R1"}, headers=cashier_headers).status_code
        == 403
    )
    count_response = client.post(
        "/stock/counts", json={"rack": "R1", "note": "Evening count"}, headers=inventory_headers
    )
    assert count_response.status_code == 201, count_response.text
    count = cast(dict[str, Any], count_response.json())
    assert count["status"] == "draft"
    assert [line["batch_no"] for line in count["lines"]] == ["B-1", "B-2"]
    assert [line["system_qty_base"] for line in count["lines"]] == [47, 10]
    assert count["difference_units"] == 0
    assert (
        client.post("/stock/counts", json={"rack": "R9"}, headers=inventory_headers).status_code
        == 422
    )

    line_first, line_second = count["lines"]
    recorded = client.put(
        f"/stock/counts/{count['id']}/counts",
        json={
            "lines": [
                {"line_id": line_first["id"], "counted_qty_base": 44},
                {"line_id": line_second["id"], "counted_qty_base": 12},
            ]
        },
        headers=inventory_headers,
    )
    assert recorded.status_code == 200, recorded.text
    assert [line["difference_qty_base"] for line in recorded.json()["lines"]] == [-3, 2]
    assert recorded.json()["difference_units"] == 5
    assert recorded.json()["difference_value_paise"] == 9000
    reviewed = client.post(f"/stock/counts/{count['id']}/review", headers=inventory_headers)
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "reviewed"
    late_update = client.put(
        f"/stock/counts/{count['id']}/counts",
        json={"lines": [{"line_id": line_first["id"], "counted_qty_base": 45}]},
        headers=inventory_headers,
    )
    assert late_update.status_code == 422
    inventory_reconcile = client.post(
        f"/stock/counts/{count['id']}/reconcile", headers=inventory_headers
    )
    assert inventory_reconcile.status_code == 403
    reconciled = client.post(f"/stock/counts/{count['id']}/reconcile", headers=manager_headers)
    assert reconciled.status_code == 200, reconciled.text
    assert reconciled.json()["status"] == "reconciled"
    assert reconciled.json()["reconciled_by"] is not None
    reconcile_again = client.post(f"/stock/counts/{count['id']}/reconcile", headers=manager_headers)
    assert reconcile_again.status_code == 422
    first_after = client.get(f"/stock/batches/{first['id']}", headers=headers).json()
    second_after = client.get(f"/stock/batches/{second['id']}", headers=headers).json()
    assert first_after["qty_on_hand"] == 44
    assert second_after["qty_on_hand"] == 12
    first_ledger = client.get(
        "/stock/ledger", params={"batch_id": first["id"]}, headers=headers
    ).json()
    assert first_ledger[0]["movement_type"] == "adjustment_out"
    assert first_ledger[0]["quantity_delta"] == -3
    assert first_ledger[0]["reference_type"] == "stock_count"
    assert first_ledger[0]["reference_id"] == count["id"]
    second_ledger = client.get(
        "/stock/ledger", params={"batch_id": second["id"]}, headers=headers
    ).json()
    assert second_ledger[0]["movement_type"] == "adjustment_in"
    assert second_ledger[0]["quantity_delta"] == 2

    draft = client.post("/stock/counts", json={"rack": "R2"}, headers=inventory_headers).json()
    unreviewed = client.post(f"/stock/counts/{draft['id']}/review", headers=inventory_headers)
    assert unreviewed.status_code == 422
    listed_counts = client.get(
        "/stock/counts", params={"status": "reconciled"}, headers=cashier_headers
    )
    assert listed_counts.status_code == 200
    assert [item["id"] for item in listed_counts.json()] == [count["id"]]
    assert client.get(f"/stock/counts/{count['id']}", headers=cashier_headers).status_code == 200
    assert client.get(f"/stock/counts/{uuid.uuid4()}", headers=cashier_headers).status_code == 404
    assert client.get("/stock/counts", params={"status": "bad"}, headers=headers).status_code == 422

    supplier = client.post("/suppliers", json={"name": "Med Supply Co"}, headers=headers).json()
    purchase = client.post(
        "/purchases/invoices",
        json={
            "supplier_id": supplier["id"],
            "supplier_invoice_no": "SINV-9",
            "invoice_date": "2026-12-01",
            "lines": [
                {
                    "product_id": product["id"],
                    "batch_no": "AC-1",
                    "expiry_date": "2027-12-31",
                    "mrp_paise": 3000,
                    "quantity_base": 10,
                    "free_qty_base": 0,
                    "purchase_rate_paise": 1800,
                    "gst_rate_basis_points": 1200,
                }
            ],
        },
        headers=headers,
    )
    assert purchase.status_code == 201, purchase.text
    recall_batch = client.get("/stock/batches", params={"search": "AC-1"}, headers=headers).json()[
        0
    ]
    sale = client.post(
        "/sales/invoices",
        json=_sale_payload(
            "inv-ac-1",
            product["id"],
            batch_id=recall_batch["id"],
            customer_name="Ravi",
            customer_phone="9876543210",
        ),
        headers=manager_headers,
    )
    assert sale.status_code == 201, sale.text
    recall = client.get("/stock/recall", params={"batch_no": "ac-1"}, headers=cashier_headers)
    assert recall.status_code == 200, recall.text
    result = cast(dict[str, Any], recall.json())
    assert result["query"] == "ac-1"
    assert len(result["batches"]) == 1
    assert result["batches"][0]["batch_no"] == "AC-1"
    assert result["batches"][0]["qty_on_hand"] == 9
    assert len(result["purchases"]) == 1
    assert result["purchases"][0]["supplier_name"] == "Med Supply Co"
    assert result["purchases"][0]["invoice_no"] == "0001"
    assert result["purchases"][0]["quantity_base"] == 10
    assert len(result["sales"]) == 1
    assert result["sales"][0]["invoice_no"] == "0001"
    assert result["sales"][0]["quantity_base"] == 1
    assert result["sales"][0]["customer_name"] == "Ravi"
    assert result["sales"][0]["customer_phone"] == "9876543210"
    empty = client.get("/stock/recall", params={"batch_no": "ZZZ"}, headers=headers)
    assert empty.status_code == 200
    assert empty.json()["batches"] == []
    assert empty.json()["purchases"] == []
    assert empty.json()["sales"] == []
    assert (
        client.get("/stock/recall", params={"batch_no": "   "}, headers=headers).status_code == 422
    )
    assert client.get("/stock/recall", headers=headers).status_code == 422
    assert client.get("/stock/recall", params={"batch_no": "AC-1"}).status_code == 401

    verify = client.get("/audit/verify", headers=headers)
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    entries = client.get("/audit", params={"limit": 200}, headers=headers).json()
    actions = {item["action"] for item in entries}
    assert {
        "batch.quarantined",
        "batch.released",
        "stock_count.created",
        "stock_count.counted",
        "stock_count.reviewed",
        "stock_count.reconciled",
    } <= actions
