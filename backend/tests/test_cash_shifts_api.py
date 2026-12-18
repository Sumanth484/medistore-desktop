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
        "/catalogue/manufacturers", json={"name": "Shift Pharma"}, headers=headers
    )
    assert manufacturer.status_code == 201, manufacturer.text
    salt = client.post("/catalogue/salts", json={"name": "Shift Salt"}, headers=headers)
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
    payment_mode: str = "cash",
) -> dict[str, Any]:
    total = quantity_base * 3000
    response = client.post(
        "/sales/invoices",
        json={
            "request_key": request_key,
            "sale_date": "2026-12-18",
            "lines": [
                {
                    "product_id": product_id,
                    "quantity_base": quantity_base,
                    "unit_price_paise": 3000,
                    "discount_paise": 0,
                }
            ],
            "payments": [{"mode": payment_mode, "amount_paise": total}],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return cast(dict[str, Any], response.json())


def test_cash_shifts_api_flow(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    _seed_rate(client, headers)
    product = _make_product(client, headers)
    _create_batch(client, headers, product["id"], opening=10)
    _create_user(client, token, "cashier", "Cashier", CASHIER_PASS)
    _create_user(client, token, "inventory", "Inventory", INVENTORY_PASS)
    cashier = auth_headers(str(login_json(client, "cashier", CASHIER_PASS)["token"]))
    inventory = auth_headers(str(login_json(client, "inventory", INVENTORY_PASS)["token"]))

    opened = client.post("/cash-shifts", json={"opening_float_paise": 5000}, headers=cashier)
    assert opened.status_code == 201, opened.text
    shift = cast(dict[str, Any], opened.json())
    assert shift["counter_name"] == "Main"
    assert shift["status"] == "open"
    assert shift["opening_float_paise"] == 5000
    assert shift["expected_cash_paise"] is None
    assert shift["counted_cash_paise"] is None
    assert shift["opened_by_username"] == "cashier"

    duplicate = client.post(
        "/cash-shifts", json={"counter_name": "main", "opening_float_paise": 0}, headers=headers
    )
    assert duplicate.status_code == 422
    second = client.post(
        "/cash-shifts",
        json={"counter_name": "Counter 2", "opening_float_paise": 1000},
        headers=headers,
    )
    assert second.status_code == 201, second.text
    second_id = second.json()["id"]
    closed_second = client.post(
        f"/cash-shifts/{second_id}/close",
        json={"counted_cash_paise": 1000},
        headers=headers,
    )
    assert closed_second.status_code == 200, closed_second.text
    assert closed_second.json()["expected_cash_paise"] == 1000
    assert closed_second.json()["counted_cash_paise"] == 1000
    assert closed_second.json()["difference_paise"] == 0
    assert closed_second.json()["closing_note"] is None
    assert closed_second.json()["closed_by_username"] == "owner"
    assert (
        client.post(
            f"/cash-shifts/{second_id}/close",
            json={"counted_cash_paise": 1000},
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/cash-shifts/current", params={"counter_name": "Counter 2"}, headers=headers
        ).status_code
        == 404
    )
    current = client.get("/cash-shifts/current", headers=headers)
    assert current.status_code == 200
    assert current.json()["id"] == shift["id"]

    cash_sale = _sell(client, cashier, product["id"], request_key="shift-sale-1", quantity_base=2)
    _sell(
        client,
        cashier,
        product["id"],
        request_key="shift-sale-2",
        quantity_base=1,
        payment_mode="upi",
    )

    expense = client.post(
        f"/cash-shifts/{shift['id']}/movements",
        json={"movement_type": "expense", "amount_paise": 500, "reason": "Cleaning"},
        headers=cashier,
    )
    assert expense.status_code == 201, expense.text
    assert expense.json()["movement_type"] == "expense"
    withdrawal = client.post(
        f"/cash-shifts/{shift['id']}/movements",
        json={"movement_type": "withdrawal", "amount_paise": 1000, "reason": "Owner draw"},
        headers=cashier,
    )
    assert withdrawal.status_code == 201, withdrawal.text
    bad_type = client.post(
        f"/cash-shifts/{shift['id']}/movements",
        json={"movement_type": "deposit", "amount_paise": 100, "reason": "Wrong"},
        headers=cashier,
    )
    assert bad_type.status_code == 422
    on_closed = client.post(
        f"/cash-shifts/{second_id}/movements",
        json={"movement_type": "expense", "amount_paise": 100, "reason": "Closed"},
        headers=cashier,
    )
    assert on_closed.status_code == 422
    assert (
        client.post(
            "/cash-shifts/00000000-0000-0000-0000-000000000000/movements",
            json={"movement_type": "expense", "amount_paise": 100, "reason": "Missing"},
            headers=cashier,
        ).status_code
        == 404
    )

    refund = client.post(
        "/sales/returns",
        json={
            "request_key": "shift-return-1",
            "invoice_id": cash_sale["id"],
            "return_date": "2026-12-19",
            "reason": "Returned",
            "refund_mode": "cash",
            "lines": [
                {
                    "invoice_line_id": cash_sale["lines"][0]["id"],
                    "quantity_base": 1,
                    "restock": True,
                }
            ],
        },
        headers=headers,
    )
    assert refund.status_code == 201, refund.text
    assert refund.json()["total_paise"] == 3000

    while_open = client.get(f"/cash-shifts/{shift['id']}", headers=headers)
    assert while_open.status_code == 200
    open_row = while_open.json()
    assert open_row["cash_sales_paise"] == 6000
    assert open_row["cash_refunds_paise"] == 3000
    assert open_row["expenses_paise"] == 500
    assert open_row["withdrawals_paise"] == 1000
    assert open_row["expected_cash_paise"] is None

    no_note = client.post(
        f"/cash-shifts/{shift['id']}/close",
        json={"counted_cash_paise": 6400},
        headers=headers,
    )
    assert no_note.status_code == 422
    closed = client.post(
        f"/cash-shifts/{shift['id']}/close",
        json={"counted_cash_paise": 6400, "closing_note": "Short by 100"},
        headers=headers,
    )
    assert closed.status_code == 200, closed.text
    closed_row = closed.json()
    assert closed_row["status"] == "closed"
    assert closed_row["expected_cash_paise"] == 6500
    assert closed_row["counted_cash_paise"] == 6400
    assert closed_row["difference_paise"] == -100
    assert closed_row["closing_note"] == "Short by 100"
    assert closed_row["cash_sales_paise"] == 6000
    assert closed_row["cash_refunds_paise"] == 3000
    assert (
        client.post(
            f"/cash-shifts/{shift['id']}/movements",
            json={"movement_type": "expense", "amount_paise": 100, "reason": "After close"},
            headers=cashier,
        ).status_code
        == 422
    )

    third = client.post(
        "/cash-shifts",
        json={"counter_name": "Counter 3", "opening_float_paise": 0},
        headers=headers,
    )
    assert third.status_code == 201, third.text
    third_id = third.json()["id"]
    third_mismatch = client.post(
        f"/cash-shifts/{third_id}/close",
        json={"counted_cash_paise": 100},
        headers=headers,
    )
    assert third_mismatch.status_code == 422
    third_closed = client.post(
        f"/cash-shifts/{third_id}/close",
        json={"counted_cash_paise": 100, "closing_note": "Extra cash"},
        headers=headers,
    )
    assert third_closed.status_code == 200, third_closed.text
    assert third_closed.json()["expected_cash_paise"] == 0
    assert third_closed.json()["difference_paise"] == 100
    assert third_closed.json()["closing_note"] == "Extra cash"

    closed_list = client.get("/cash-shifts", params={"status": "closed"}, headers=headers)
    assert closed_list.status_code == 200
    assert len(closed_list.json()) == 3
    open_list = client.get("/cash-shifts", params={"status": "open"}, headers=headers)
    assert open_list.json() == []
    assert (
        client.get("/cash-shifts", params={"status": "weird"}, headers=headers).status_code == 422
    )
    movements = client.get(f"/cash-shifts/{shift['id']}/movements", headers=headers)
    assert movements.status_code == 200
    rows = cast(list[dict[str, Any]], movements.json())
    assert {row["reason"] for row in rows} == {"Cleaning", "Owner draw"}
    assert {row["amount_paise"] for row in rows} == {500, 1000}
    assert (
        client.get("/cash-shifts/00000000-0000-0000-0000-000000000000", headers=headers).status_code
        == 404
    )

    assert (
        client.post("/cash-shifts", json={"opening_float_paise": 0}, headers=inventory).status_code
        == 403
    )
    assert client.get("/cash-shifts", headers=inventory).status_code == 200
    assert client.get("/cash-shifts").status_code == 401

    entries = client.get("/audit", params={"limit": 200}, headers=headers).json()
    actions = {entry["action"] for entry in entries}
    assert {
        "cash_shift.opened",
        "cash_shift.closed",
        "cash_movement.recorded",
    } <= actions
    assert client.get("/audit/verify", headers=headers).json()["valid"] is True
