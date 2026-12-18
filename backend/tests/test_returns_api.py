from typing import Any, cast

from fastapi.testclient import TestClient

from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

CASHIER_PASS = "cashier-pass-1"
PHARMACIST_PASS = "pharmacist-pass-1"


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
        "/catalogue/manufacturers", json={"name": "Return Pharma"}, headers=headers
    )
    assert manufacturer.status_code == 201, manufacturer.text
    salt = client.post("/catalogue/salts", json={"name": "Return Salt"}, headers=headers)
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
    sale_date: str = "2026-12-18",
    **extra: Any,
) -> dict[str, Any]:
    total = quantity_base * 3000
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
            "payments": [{"mode": "cash", "amount_paise": total}],
            **extra,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return cast(dict[str, Any], response.json())


def _batch_qty(client: TestClient, headers: dict[str, str], product_id: str) -> int:
    response = client.get("/stock/batches", params={"product_id": product_id}, headers=headers)
    assert response.status_code == 200
    rows = cast(list[dict[str, Any]], response.json())
    return int(rows[0]["qty_on_hand"])


def test_returns_api_flow(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    _seed_rate(client, headers)
    profile = client.put("/settings/shop_profile", json={"state": "Telangana"}, headers=headers)
    assert profile.status_code == 200, profile.text
    product = _make_product(client, headers)
    _create_batch(client, headers, product["id"], opening=10)
    _create_user(client, token, "cashier", "Cashier", CASHIER_PASS)
    _create_user(client, token, "pharmacist", "Pharmacist", PHARMACIST_PASS)
    cashier = auth_headers(str(login_json(client, "cashier", CASHIER_PASS)["token"]))
    pharmacist = auth_headers(str(login_json(client, "pharmacist", PHARMACIST_PASS)["token"]))

    invoice = _sell(client, headers, product["id"], request_key="sale-1", quantity_base=5)
    assert invoice["total_paise"] == 15000
    assert invoice["taxable_paise"] == 13393
    assert invoice["tax_paise"] == 1607
    line_id = invoice["lines"][0]["id"]
    assert _batch_qty(client, headers, product["id"]) == 5

    cashier_return = client.post(
        "/sales/returns",
        json={
            "request_key": "ret-cashier",
            "invoice_id": invoice["id"],
            "reason": "Not needed",
            "refund_mode": "cash",
            "lines": [{"invoice_line_id": line_id, "quantity_base": 1}],
        },
        headers=cashier,
    )
    assert cashier_return.status_code == 403

    first_payload: dict[str, Any] = {
        "request_key": "ret-1",
        "invoice_id": invoice["id"],
        "return_date": "2026-12-20",
        "reason": "Customer changed mind",
        "refund_mode": "cash",
        "lines": [{"invoice_line_id": line_id, "quantity_base": 2, "restock": True}],
    }
    first = client.post("/sales/returns", json=first_payload, headers=pharmacist)
    assert first.status_code == 201, first.text
    note = cast(dict[str, Any], first.json())
    assert note["credit_note_no"] == "0001"
    assert note["financial_year"] == "2026-27"
    assert note["invoice_no"] == invoice["invoice_no"]
    assert note["total_paise"] == 6000
    assert note["taxable_paise"] == 5357
    assert note["tax_paise"] == 643
    assert note["cgst_paise"] == 321
    assert note["sgst_paise"] == 322
    assert note["igst_paise"] == 0
    assert note["refund_mode"] == "cash"
    note_line = note["lines"][0]
    assert note_line["product_name"] == "Cetirizine"
    assert note_line["batch_no"] == "B-1"
    assert note_line["restock"] is True
    assert note_line["gst_rate_basis_points"] == 1200
    assert _batch_qty(client, headers, product["id"]) == 7

    replay = client.post("/sales/returns", json=first_payload, headers=pharmacist)
    assert replay.status_code == 201, replay.text
    assert replay.json()["id"] == note["id"]
    assert _batch_qty(client, headers, product["id"]) == 7

    second = client.post(
        "/sales/returns",
        json={
            "request_key": "ret-2",
            "invoice_id": invoice["id"],
            "return_date": "2026-12-21",
            "reason": "Damaged strip",
            "refund_mode": "upi",
            "refund_reference": "UPI-R1",
            "lines": [{"invoice_line_id": line_id, "quantity_base": 1, "restock": False}],
        },
        headers=pharmacist,
    )
    assert second.status_code == 201, second.text
    second_note = cast(dict[str, Any], second.json())
    assert second_note["credit_note_no"] == "0002"
    assert second_note["total_paise"] == 3000
    assert second_note["taxable_paise"] == 2679
    assert second_note["tax_paise"] == 321
    assert second_note["cgst_paise"] == 160
    assert second_note["sgst_paise"] == 161
    assert second_note["refund_reference"] == "UPI-R1"
    assert second_note["lines"][0]["restock"] is False
    assert _batch_qty(client, headers, product["id"]) == 7

    third = client.post(
        "/sales/returns",
        json={
            "request_key": "ret-3",
            "invoice_id": invoice["id"],
            "return_date": "2026-12-22",
            "reason": "Full return of the rest",
            "refund_mode": "cash",
            "lines": [{"invoice_line_id": line_id, "quantity_base": 2, "restock": True}],
        },
        headers=pharmacist,
    )
    assert third.status_code == 201, third.text
    third_note = cast(dict[str, Any], third.json())
    assert third_note["credit_note_no"] == "0003"
    assert third_note["total_paise"] == 6000
    assert third_note["taxable_paise"] == 5357
    assert third_note["tax_paise"] == 643
    assert third_note["cgst_paise"] == 321
    assert third_note["sgst_paise"] == 322
    assert _batch_qty(client, headers, product["id"]) == 9
    assert (
        note["total_paise"] + second_note["total_paise"] + third_note["total_paise"]
        == invoice["total_paise"]
    )
    assert (
        note["taxable_paise"] + second_note["taxable_paise"] + third_note["taxable_paise"]
        == invoice["taxable_paise"]
    )
    assert note["tax_paise"] + second_note["tax_paise"] + third_note["tax_paise"] == 1607

    over_return = client.post(
        "/sales/returns",
        json={
            "request_key": "ret-4",
            "invoice_id": invoice["id"],
            "return_date": "2026-12-22",
            "reason": "Too many",
            "refund_mode": "cash",
            "lines": [{"invoice_line_id": line_id, "quantity_base": 1}],
        },
        headers=pharmacist,
    )
    assert over_return.status_code == 422
    bad_mode = client.post(
        "/sales/returns",
        json={
            "request_key": "ret-bad-mode",
            "invoice_id": invoice["id"],
            "return_date": "2026-12-22",
            "reason": "Bad mode",
            "refund_mode": "bitcoin",
            "lines": [{"invoice_line_id": line_id, "quantity_base": 1}],
        },
        headers=pharmacist,
    )
    assert bad_mode.status_code == 422
    before_sale = client.post(
        "/sales/returns",
        json={
            "request_key": "ret-early",
            "invoice_id": invoice["id"],
            "return_date": "2026-12-01",
            "reason": "Before sale",
            "refund_mode": "cash",
            "lines": [{"invoice_line_id": line_id, "quantity_base": 1}],
        },
        headers=pharmacist,
    )
    assert before_sale.status_code == 422

    other_invoice = _sell(client, headers, product["id"], request_key="sale-2", quantity_base=1)
    other_line_id = other_invoice["lines"][0]["id"]
    wrong_invoice = client.post(
        "/sales/returns",
        json={
            "request_key": "ret-wrong-invoice",
            "invoice_id": invoice["id"],
            "return_date": "2026-12-22",
            "reason": "Wrong invoice",
            "refund_mode": "cash",
            "lines": [{"invoice_line_id": other_line_id, "quantity_base": 1}],
        },
        headers=pharmacist,
    )
    assert wrong_invoice.status_code == 422
    assert (
        client.post(
            "/sales/returns",
            json={
                "request_key": "ret-unknown",
                "invoice_id": "00000000-0000-0000-0000-000000000000",
                "return_date": "2026-12-22",
                "reason": "Unknown invoice",
                "refund_mode": "cash",
                "lines": [{"invoice_line_id": line_id, "quantity_base": 1}],
            },
            headers=pharmacist,
        ).status_code
        == 404
    )

    interstate_sale = _sell(
        client,
        headers,
        product["id"],
        request_key="sale-3",
        quantity_base=1,
        sale_date="2027-04-15",
        customer_state="Karnataka",
    )
    assert interstate_sale["invoice_no"] == "0001"
    assert interstate_sale["financial_year"] == "2027-28"
    assert interstate_sale["igst_paise"] == 321
    interstate_return = client.post(
        "/sales/returns",
        json={
            "request_key": "ret-5",
            "invoice_id": interstate_sale["id"],
            "return_date": "2027-05-01",
            "reason": "Customer returned",
            "refund_mode": "bank",
            "lines": [
                {
                    "invoice_line_id": interstate_sale["lines"][0]["id"],
                    "quantity_base": 1,
                }
            ],
        },
        headers=pharmacist,
    )
    assert interstate_return.status_code == 201, interstate_return.text
    interstate_note = cast(dict[str, Any], interstate_return.json())
    assert interstate_note["credit_note_no"] == "0001"
    assert interstate_note["financial_year"] == "2027-28"
    assert interstate_note["taxable_paise"] == 2679
    assert interstate_note["tax_paise"] == 321
    assert interstate_note["igst_paise"] == 321
    assert interstate_note["cgst_paise"] == 0
    assert interstate_note["sgst_paise"] == 0

    listed = client.get("/sales/returns", params={"invoice_id": invoice["id"]}, headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 3
    filtered = client.get(
        "/sales/returns",
        params={"from_date": "2026-12-20", "to_date": "2026-12-20"},
        headers=headers,
    )
    assert [row["id"] for row in filtered.json()] == [note["id"]]
    fetched = client.get(f"/sales/returns/{note['id']}", headers=cashier)
    assert fetched.status_code == 200
    assert fetched.json()["credit_note_no"] == "0001"
    assert (
        client.get(
            "/sales/returns/00000000-0000-0000-0000-000000000000", headers=headers
        ).status_code
        == 404
    )

    ledger = client.get("/stock/ledger", params={"product_id": product["id"]}, headers=headers)
    assert ledger.status_code == 200
    return_rows = [row for row in ledger.json() if row["movement_type"] == "sale_return"]
    assert sorted(row["quantity_delta"] for row in return_rows) == [1, 2, 2]
    assert all(row["reference_type"] == "sale_return" for row in return_rows)

    assert client.get("/sales/returns").status_code == 401
    entries = client.get("/audit", params={"limit": 200}, headers=headers).json()
    actions = {entry["action"] for entry in entries}
    assert "sale.returned" in actions
    assert client.get("/audit/verify", headers=headers).json()["valid"] is True
