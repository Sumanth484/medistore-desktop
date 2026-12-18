from typing import Any, cast

from fastapi.testclient import TestClient

from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

MANAGER_PASS = "manager-pass-1"
CASHIER_PASS = "cashier-pass-1"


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


def _invoice_payload(supplier_id: str, product_id: str, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "supplier_id": supplier_id,
        "supplier_invoice_no": "SINV-1",
        "invoice_date": "2026-12-01",
        "lines": [
            {
                "product_id": product_id,
                "batch_no": "B-1",
                "expiry_date": "2027-06-30",
                "mrp_paise": 3000,
                "quantity_base": 10,
                "free_qty_base": 2,
                "purchase_rate_paise": 1800,
                "gst_rate_basis_points": 1200,
            }
        ],
    }
    payload.update(overrides)
    return payload


def test_purchases_api_flow(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    product = _seed_product(client, token)

    supplier_response = client.post(
        "/suppliers",
        json={"name": "Med Supply Co", "phone": "9876543210", "gstin": "36abcdefghijklm"},
        headers=headers,
    )
    assert supplier_response.status_code == 201, supplier_response.text
    supplier = supplier_response.json()
    assert supplier["gstin"] == "36ABCDEFGHIJKLM"
    assert supplier["balance_paise"] == 0
    duplicate_supplier = client.post("/suppliers", json={"name": "med supply co"}, headers=headers)
    assert duplicate_supplier.status_code == 422
    patched_supplier = client.patch(
        f"/suppliers/{supplier['id']}",
        json={"address": "Hyderabad", "phone": None},
        headers=headers,
    )
    assert patched_supplier.status_code == 200
    assert patched_supplier.json()["address"] == "Hyderabad"
    assert patched_supplier.json()["phone"] is None
    listed_suppliers = client.get("/suppliers", params={"search": "med"}, headers=headers)
    assert listed_suppliers.status_code == 200
    assert [item["id"] for item in listed_suppliers.json()] == [supplier["id"]]

    posted = client.post(
        "/purchases/invoices",
        json=_invoice_payload(supplier["id"], product["id"]),
        headers=headers,
    )
    assert posted.status_code == 201, posted.text
    invoice = posted.json()
    assert invoice["invoice_no"] == "0001"
    assert invoice["supplier_name"] == "Med Supply Co"
    assert invoice["subtotal_paise"] == 18000
    assert invoice["tax_paise"] == 2160
    assert invoice["total_paise"] == 20160
    line = invoice["lines"][0]
    assert line["product_name"] == "Dolo 650"
    assert line["effective_cost_paise"] == 1680

    duplicate_invoice = client.post(
        "/purchases/invoices",
        json=_invoice_payload(supplier["id"], product["id"]),
        headers=headers,
    )
    assert duplicate_invoice.status_code == 422
    empty_lines = client.post(
        "/purchases/invoices",
        json=_invoice_payload(supplier["id"], product["id"], lines=[]),
        headers=headers,
    )
    assert empty_lines.status_code == 422
    unknown_supplier = client.post(
        "/purchases/invoices",
        json=_invoice_payload(
            "00000000-0000-0000-0000-000000000000", product["id"], supplier_invoice_no="X"
        ),
        headers=headers,
    )
    assert unknown_supplier.status_code == 404

    batches = client.get("/stock/batches", params={"product_id": product["id"]}, headers=headers)
    assert batches.status_code == 200
    assert batches.json()[0]["qty_on_hand"] == 12

    fetched = client.get(f"/purchases/invoices/{invoice['id']}", headers=headers)
    assert fetched.status_code == 200
    listed_invoices = client.get(
        "/purchases/invoices", params={"supplier_id": supplier["id"]}, headers=headers
    )
    assert [item["id"] for item in listed_invoices.json()] == [invoice["id"]]
    supplier_after = client.get(f"/suppliers/{supplier['id']}", headers=headers)
    assert supplier_after.json()["balance_paise"] == 20160

    payment = client.post(
        f"/suppliers/{supplier['id']}/payments",
        json={"amount_paise": 5000, "paid_on": "2026-12-05", "mode": "upi"},
        headers=headers,
    )
    assert payment.status_code == 201, payment.text
    overpay = client.post(
        f"/suppliers/{supplier['id']}/payments",
        json={"amount_paise": 99999, "paid_on": "2026-12-05", "mode": "cash"},
        headers=headers,
    )
    assert overpay.status_code == 422
    payments = client.get(f"/suppliers/{supplier['id']}/payments", headers=headers)
    assert payments.status_code == 200
    assert len(payments.json()) == 1

    returned = client.post(
        "/purchases/returns",
        json={
            "invoice_id": invoice["id"],
            "return_date": "2026-12-10",
            "reason": "Near expiry",
            "lines": [{"invoice_line_id": line["id"], "quantity_base": 2}],
        },
        headers=headers,
    )
    assert returned.status_code == 201, returned.text
    debit_note = returned.json()
    assert debit_note["debit_note_no"] == "0001"
    assert debit_note["total_paise"] == 3360
    assert debit_note["lines"][0]["product_name"] == "Dolo 650"
    too_many = client.post(
        "/purchases/returns",
        json={
            "invoice_id": invoice["id"],
            "return_date": "2026-12-10",
            "reason": "Too many",
            "lines": [{"invoice_line_id": line["id"], "quantity_base": 11}],
        },
        headers=headers,
    )
    assert too_many.status_code == 422
    returns = client.get(
        "/purchases/returns", params={"supplier_id": supplier["id"]}, headers=headers
    )
    assert returns.status_code == 200
    assert len(returns.json()) == 1
    batches_after = client.get(
        "/stock/batches", params={"product_id": product["id"]}, headers=headers
    )
    assert batches_after.json()[0]["qty_on_hand"] == 10
    ledger = client.get("/stock/ledger", params={"product_id": product["id"]}, headers=headers)
    assert ledger.json()[0]["movement_type"] == "purchase_return"

    dues = client.get("/purchases/dues", params={"as_of": "2026-12-18"}, headers=headers)
    assert dues.status_code == 200
    rows = {row["supplier_id"]: row for row in dues.json()}
    assert rows[supplier["id"]]["outstanding_paise"] == 20160 - 5000 - 3360
    assert rows[supplier["id"]]["current_paise"] == 11800
    assert rows[supplier["id"]]["as_of"] == "2026-12-18"

    verify = client.get("/audit/verify", headers=headers)
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    entries = client.get("/audit", params={"limit": 200}, headers=headers).json()
    assert isinstance(entries, list)
    actions = {entry["action"] for entry in entries}
    assert {
        "supplier.created",
        "supplier.updated",
        "purchase.posted",
        "supplier_payment.recorded",
        "purchase_return.posted",
    } <= actions


def test_purchase_permissions(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    product = _seed_product(client, token)
    _create_user(client, token, "manager", "Manager", MANAGER_PASS)
    _create_user(client, token, "cashier", "Cashier", CASHIER_PASS)
    manager_token = login_json(client, "manager", MANAGER_PASS)["token"]
    cashier_token = login_json(client, "cashier", CASHIER_PASS)["token"]
    supplier = client.post("/suppliers", json={"name": "Owner Supplier"}, headers=headers).json()

    assert client.get("/suppliers").status_code == 401
    assert client.get("/suppliers", headers=auth_headers(cashier_token)).status_code == 200
    assert client.get("/purchases/invoices", headers=auth_headers(cashier_token)).status_code == 200
    assert client.get("/purchases/dues", headers=auth_headers(cashier_token)).status_code == 200
    assert (
        client.post(
            "/suppliers", json={"name": "Cashier Supplier"}, headers=auth_headers(cashier_token)
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/purchases/invoices",
            json=_invoice_payload(supplier["id"], product["id"]),
            headers=auth_headers(cashier_token),
        ).status_code
        == 403
    )
    manager_supplier = client.post(
        "/suppliers", json={"name": "Manager Supplier"}, headers=auth_headers(manager_token)
    )
    assert manager_supplier.status_code == 201, manager_supplier.text
    manager_invoice = client.post(
        "/purchases/invoices",
        json=_invoice_payload(manager_supplier.json()["id"], product["id"]),
        headers=auth_headers(manager_token),
    )
    assert manager_invoice.status_code == 201, manager_invoice.text
    assert (
        client.post(
            f"/suppliers/{manager_supplier.json()['id']}/payments",
            json={"amount_paise": 100, "paid_on": "2026-12-05", "mode": "cash"},
            headers=auth_headers(cashier_token),
        ).status_code
        == 403
    )
    assert client.get(f"/suppliers/{supplier['id']}", headers=headers).status_code == 200
    assert (
        client.get("/suppliers/00000000-0000-0000-0000-000000000000", headers=headers).status_code
        == 404
    )
