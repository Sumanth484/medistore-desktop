from typing import Any, cast

from fastapi.testclient import TestClient

from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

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


def _seed_rate(client: TestClient, headers: dict[str, str]) -> None:
    response = client.post(
        "/catalogue/tax-rates",
        json={"name": "GST 12%", "rate_basis_points": 1200, "effective_from": "2020-01-01"},
        headers=headers,
    )
    assert response.status_code == 201, response.text


def _make_product(client: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    manufacturer = client.post(
        "/catalogue/manufacturers", json={"name": "Credit Pharma"}, headers=headers
    )
    assert manufacturer.status_code == 201, manufacturer.text
    salt = client.post("/catalogue/salts", json={"name": "Credit Salt"}, headers=headers)
    assert salt.status_code == 201, salt.text
    product = client.post(
        "/catalogue/products",
        json={
            "name": "Cetirizine",
            "product_type": "medicine",
            "manufacturer_id": manufacturer.json()["id"],
            "base_unit": "tablet",
            "hsn_code": "30049099",
            "schedule": "OTC",
            "gst_rate_basis_points": 1200,
            "salts": [{"salt_id": salt.json()["id"], "strength": "10 mg"}],
            "pack_units": [{"name": "strip", "factor": 10}],
        },
        headers=headers,
    )
    assert product.status_code == 201, product.text
    return cast(dict[str, Any], product.json())


def _create_batch(
    client: TestClient, headers: dict[str, str], product_id: str, opening: int = 10
) -> None:
    response = client.post(
        "/stock/batches",
        json={
            "product_id": product_id,
            "batch_no": "B-1",
            "expiry_date": "2027-06-30",
            "mrp_paise": 3000,
            "purchase_rate_paise": 1800,
            "opening_qty_base": opening,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text


def _sell(
    client: TestClient,
    headers: dict[str, str],
    product_id: str,
    *,
    request_key: str,
    quantity_base: int,
    payments: list[dict[str, Any]],
    sale_date: str = "2026-12-18",
    **extra: Any,
) -> dict[str, Any]:
    response = client.post(
        "/sales/invoices",
        json={
            "request_key": request_key,
            "sale_date": sale_date,
            "lines": [
                {
                    "product_id": product_id,
                    "quantity_base": quantity_base,
                    "unit_price_paise": 3000,
                    "discount_paise": 0,
                }
            ],
            "payments": payments,
            **extra,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return cast(dict[str, Any], response.json())


def _customer_row(client: TestClient, headers: dict[str, str], customer_id: str) -> dict[str, Any]:
    response = client.get(f"/customers/{customer_id}", headers=headers)
    assert response.status_code == 200, response.text
    return cast(dict[str, Any], response.json())


def test_customers_credit_flow(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    _seed_rate(client, headers)
    product = _make_product(client, headers)
    _create_batch(client, headers, product["id"], opening=10)
    _create_user(client, token, "cashier", "Cashier", CASHIER_PASS)
    _create_user(client, token, "inventory", "Inventory", INVENTORY_PASS)
    cashier = auth_headers(str(login_json(client, "cashier", CASHIER_PASS)["token"]))
    inventory = auth_headers(str(login_json(client, "inventory", INVENTORY_PASS)["token"]))

    created = client.post(
        "/customers",
        json={"name": "Ravi Kumar", "phone": "9876543210", "credit_limit_paise": 10000},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    customer = cast(dict[str, Any], created.json())
    assert customer["balance_paise"] == 0
    assert customer["available_credit_paise"] == 10000
    assert customer["is_active"] is True
    assert (
        client.post(
            "/customers",
            json={"name": "Duplicate", "phone": "9876543210"},
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/customers",
            json={"name": "Bad Phone", "phone": "abc"},
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/customers",
            json={"name": "Too Much", "phone": "9876543299", "credit_limit_paise": -1},
            headers=headers,
        ).status_code
        == 422
    )
    patched = client.patch(
        f"/customers/{customer['id']}",
        json={"credit_limit_paise": 8000, "name": "Ravi K"},
        headers=headers,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["credit_limit_paise"] == 8000
    assert patched.json()["available_credit_paise"] == 8000
    assert patched.json()["name"] == "Ravi K"
    listed = client.get("/customers", params={"search": "98765"}, headers=headers)
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [customer["id"]]

    assert (
        client.post(
            "/customers", json={"name": "Blocked", "phone": "9000000001"}, headers=inventory
        ).status_code
        == 403
    )
    assert client.get("/customers", headers=inventory).status_code == 200
    assert client.get("/customers").status_code == 401
    cashier_customer = client.post(
        "/customers",
        json={"name": "Cashier Customer", "phone": "9000000002"},
        headers=cashier,
    )
    assert cashier_customer.status_code == 201, cashier_customer.text

    sale = _sell(
        client,
        headers,
        product["id"],
        request_key="credit-sale-1",
        quantity_base=2,
        payments=[{"mode": "cash", "amount_paise": 1000}],
        customer_id=customer["id"],
    )
    assert sale["paid_paise"] == 1000
    assert sale["total_paise"] == 6000
    assert sale["customer_id"] == customer["id"]
    row = _customer_row(client, headers, customer["id"])
    assert row["balance_paise"] == 5000
    assert row["available_credit_paise"] == 3000

    over_limit = client.post(
        "/sales/invoices",
        json={
            "request_key": "credit-sale-2",
            "sale_date": "2026-12-18",
            "customer_id": customer["id"],
            "lines": [
                {
                    "product_id": product["id"],
                    "quantity_base": 2,
                    "unit_price_paise": 3000,
                    "discount_paise": 0,
                }
            ],
            "payments": [],
        },
        headers=headers,
    )
    assert over_limit.status_code == 422
    assert _customer_row(client, headers, customer["id"])["balance_paise"] == 5000

    paid_sale = _sell(
        client,
        headers,
        product["id"],
        request_key="credit-sale-3",
        quantity_base=1,
        payments=[{"mode": "cash", "amount_paise": 3000}],
        customer_id=customer["id"],
        sale_date="2026-12-19",
    )
    assert paid_sale["paid_paise"] == 3000
    assert _customer_row(client, headers, customer["id"])["balance_paise"] == 5000

    collection = client.post(
        f"/customers/{customer['id']}/payments",
        json={"amount_paise": 2000, "received_on": "2026-12-15", "mode": "cash"},
        headers=cashier,
    )
    assert collection.status_code == 201, collection.text
    assert collection.json()["amount_paise"] == 2000
    over_collect = client.post(
        f"/customers/{customer['id']}/payments",
        json={"amount_paise": 99999, "received_on": "2026-12-15", "mode": "cash"},
        headers=cashier,
    )
    assert over_collect.status_code == 422
    assert _customer_row(client, headers, customer["id"])["balance_paise"] == 3000
    payments = client.get(f"/customers/{customer['id']}/payments", headers=headers)
    assert payments.status_code == 200
    assert len(payments.json()) == 1
    ledger = client.get(f"/customers/{customer['id']}/ledger", headers=headers)
    assert ledger.status_code == 200
    entries = cast(list[dict[str, Any]], ledger.json())
    assert [item["entry_type"] for item in entries] == ["collection", "sale"]
    assert entries[0]["amount_paise"] == -2000
    assert entries[0]["balance_after"] == 3000
    assert entries[1]["amount_paise"] == 5000
    assert entries[1]["balance_after"] == 5000
    assert entries[1]["reference_type"] == "sale_invoice"

    credit_return = client.post(
        "/sales/returns",
        json={
            "request_key": "credit-return-1",
            "invoice_id": sale["id"],
            "return_date": "2026-12-19",
            "reason": "Damaged strip",
            "refund_mode": "credit",
            "lines": [
                {
                    "invoice_line_id": sale["lines"][0]["id"],
                    "quantity_base": 1,
                    "restock": True,
                }
            ],
        },
        headers=headers,
    )
    assert credit_return.status_code == 201, credit_return.text
    note = cast(dict[str, Any], credit_return.json())
    assert note["refund_mode"] == "credit"
    assert note["total_paise"] == 3000
    assert note["taxable_paise"] == 2679
    assert note["tax_paise"] == 321
    assert note["cgst_paise"] == 160
    assert note["sgst_paise"] == 161
    assert _customer_row(client, headers, customer["id"])["balance_paise"] == 0
    ledger_after = client.get(f"/customers/{customer['id']}/ledger", headers=headers)
    latest = ledger_after.json()[0]
    assert latest["entry_type"] == "return"
    assert latest["amount_paise"] == -3000
    assert latest["balance_after"] == 0
    assert latest["reference_type"] == "sale_return"

    walk_in = _sell(
        client,
        headers,
        product["id"],
        request_key="walk-in-1",
        quantity_base=1,
        payments=[{"mode": "cash", "amount_paise": 3000}],
        sale_date="2026-12-17",
    )
    no_customer_refund = client.post(
        "/sales/returns",
        json={
            "request_key": "credit-return-2",
            "invoice_id": walk_in["id"],
            "return_date": "2026-12-18",
            "reason": "No customer",
            "refund_mode": "credit",
            "lines": [
                {
                    "invoice_line_id": walk_in["lines"][0]["id"],
                    "quantity_base": 1,
                    "restock": True,
                }
            ],
        },
        headers=headers,
    )
    assert no_customer_refund.status_code == 422

    meena = client.post(
        "/customers",
        json={"name": "Meena", "phone": "9876500001", "credit_limit_paise": 50000},
        headers=headers,
    )
    assert meena.status_code == 201, meena.text
    meena_id = meena.json()["id"]
    _sell(
        client,
        headers,
        product["id"],
        request_key="meena-1",
        quantity_base=1,
        payments=[],
        sale_date="2026-08-01",
        customer_id=meena_id,
    )
    _sell(
        client,
        headers,
        product["id"],
        request_key="meena-2",
        quantity_base=1,
        payments=[{"mode": "cash", "amount_paise": 1000}],
        sale_date="2026-11-01",
        customer_id=meena_id,
    )
    _sell(
        client,
        headers,
        product["id"],
        request_key="meena-3",
        quantity_base=1,
        payments=[],
        sale_date="2026-11-25",
        customer_id=meena_id,
    )
    meena_collection = client.post(
        f"/customers/{meena_id}/payments",
        json={"amount_paise": 1500, "received_on": "2026-12-01", "mode": "upi"},
        headers=cashier,
    )
    assert meena_collection.status_code == 201, meena_collection.text
    ageing = client.get("/customers/ageing", params={"as_of": "2026-12-18"}, headers=headers)
    assert ageing.status_code == 200
    rows = {row["customer_id"]: row for row in ageing.json()}
    assert customer["id"] not in rows
    assert rows[meena_id]["customer_name"] == "Meena"
    assert rows[meena_id]["phone"] == "9876500001"
    assert rows[meena_id]["outstanding_paise"] == 6500
    assert rows[meena_id]["current_paise"] == 3000
    assert rows[meena_id]["days_31_60_paise"] == 2000
    assert rows[meena_id]["days_61_90_paise"] == 0
    assert rows[meena_id]["over_90_paise"] == 1500
    assert rows[meena_id]["as_of"] == "2026-12-18"

    assert (
        client.get("/customers/00000000-0000-0000-0000-000000000000", headers=headers).status_code
        == 404
    )
    assert (
        client.post(
            "/customers/00000000-0000-0000-0000-000000000000/payments",
            json={"amount_paise": 100, "received_on": "2026-12-15", "mode": "cash"},
            headers=headers,
        ).status_code
        == 404
    )
    entries_audit = client.get("/audit", params={"limit": 200}, headers=headers).json()
    actions = {entry["action"] for entry in entries_audit}
    assert {
        "customer.created",
        "customer.updated",
        "customer_payment.recorded",
        "sale.finalised",
        "sale.returned",
    } <= actions
    assert client.get("/audit/verify", headers=headers).json()["valid"] is True
