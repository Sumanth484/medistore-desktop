from typing import Any, cast

from fastapi.testclient import TestClient

from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

CASHIER_PASS = "cashier-pass-1"
PHARMACIST_PASS = "pharmacist-pass-1"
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


def _make_product(
    client: TestClient, headers: dict[str, str], name: str, schedule: str
) -> dict[str, Any]:
    manufacturer = client.post(
        "/catalogue/manufacturers", json={"name": f"{name} Pharma"}, headers=headers
    )
    assert manufacturer.status_code == 201, manufacturer.text
    salt = client.post("/catalogue/salts", json={"name": f"{name} Salt"}, headers=headers)
    assert salt.status_code == 201, salt.text
    product = client.post(
        "/catalogue/products",
        json={
            "name": name,
            "product_type": "medicine",
            "manufacturer_id": manufacturer.json()["id"],
            "base_unit": "tablet",
            "hsn_code": "30049099",
            "schedule": schedule,
            "gst_rate_basis_points": 1200,
            "salts": [{"salt_id": salt.json()["id"], "strength": "500 mg"}],
            "pack_units": [{"name": "strip", "factor": 10}],
        },
        headers=headers,
    )
    assert product.status_code == 201, product.text
    return cast(dict[str, Any], product.json())


def _create_batch(
    client: TestClient,
    headers: dict[str, str],
    product_id: str,
    *,
    batch_no: str = "B-1",
    expiry: str = "2027-06-30",
    opening: int = 5,
    mrp: int = 3000,
) -> dict[str, Any]:
    response = client.post(
        "/stock/batches",
        json={
            "product_id": product_id,
            "batch_no": batch_no,
            "expiry_date": expiry,
            "mrp_paise": mrp,
            "purchase_rate_paise": 1800,
            "opening_qty_base": opening,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return cast(dict[str, Any], response.json())


def _payload(
    request_key: str,
    product_id: str,
    *,
    quantity_base: int = 1,
    unit_price_paise: int = 3000,
    discount_paise: int = 0,
    payments: list[dict[str, Any]] | None = None,
    line_extra: dict[str, Any] | None = None,
    sale_date: str = "2026-12-18",
    **extra: Any,
) -> dict[str, Any]:
    line: dict[str, Any] = {
        "product_id": product_id,
        "quantity_base": quantity_base,
        "unit_price_paise": unit_price_paise,
        "discount_paise": discount_paise,
    }
    if line_extra:
        line.update(line_extra)
    total = quantity_base * unit_price_paise - discount_paise
    payload: dict[str, Any] = {
        "request_key": request_key,
        "sale_date": sale_date,
        "lines": [line],
        "payments": [{"mode": "cash", "amount_paise": total}] if payments is None else payments,
    }
    payload.update(extra)
    return payload


def _batch_qty(client: TestClient, headers: dict[str, str], product_id: str, batch_no: str) -> int:
    response = client.get("/stock/batches", params={"product_id": product_id}, headers=headers)
    assert response.status_code == 200
    rows = cast(list[dict[str, Any]], response.json())
    return next(int(row["qty_on_hand"]) for row in rows if row["batch_no"] == batch_no)


def test_sale_api_flow(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    _seed_rate(client, headers)
    profile = client.put("/settings/shop_profile", json={"state": "Telangana"}, headers=headers)
    assert profile.status_code == 200, profile.text
    product = _make_product(client, headers, "Dolo 650", "H")
    b1 = _create_batch(client, headers, product["id"], batch_no="B-1", opening=5)
    b2 = _create_batch(
        client, headers, product["id"], batch_no="B-2", expiry="2027-12-31", opening=10
    )
    prescriber: dict[str, Any] = {
        "customer_name": "Ravi Kumar",
        "prescriber_name": "Dr Rao",
        "prescriber_reg_no": "TS-12345",
    }

    posted = client.post(
        "/sales/invoices",
        json=_payload(
            "sale-req-0001",
            product["id"],
            quantity_base=2,
            discount_paise=100,
            payments=[
                {"mode": "cash", "amount_paise": 4000},
                {"mode": "upi", "amount_paise": 1900, "reference": "UPI-1"},
            ],
            **prescriber,
        ),
        headers=headers,
    )
    assert posted.status_code == 201, posted.text
    invoice = cast(dict[str, Any], posted.json())
    assert invoice["invoice_no"] == "0001"
    assert invoice["financial_year"] == "2026-27"
    assert invoice["status"] == "finalised"
    assert invoice["gross_paise"] == 6000
    assert invoice["discount_paise"] == 100
    assert invoice["taxable_paise"] == 5268
    assert invoice["tax_paise"] == 632
    assert invoice["cgst_paise"] == 316
    assert invoice["sgst_paise"] == 316
    assert invoice["igst_paise"] == 0
    assert invoice["total_paise"] == 5900
    assert invoice["inter_state"] is False
    line = invoice["lines"][0]
    assert line["product_name"] == "Dolo 650"
    assert line["batch_no"] == "B-1"
    assert line["batch_id"] == b1["id"]
    assert line["schedule"] == "H"
    assert line["batch_override_reason"] is None
    assert line["total_paise"] == 5900
    assert [item["mode"] for item in invoice["payments"]] == ["cash", "upi"]

    replay = client.post(
        "/sales/invoices",
        json=_payload(
            "sale-req-0001",
            product["id"],
            quantity_base=2,
            discount_paise=100,
            payments=[
                {"mode": "cash", "amount_paise": 4000},
                {"mode": "upi", "amount_paise": 1900, "reference": "UPI-1"},
            ],
            **prescriber,
        ),
        headers=headers,
    )
    assert replay.status_code == 201, replay.text
    assert replay.json()["id"] == invoice["id"]
    assert _batch_qty(client, headers, product["id"], "B-1") == 3
    ledger = client.get("/stock/ledger", params={"product_id": product["id"]}, headers=headers)
    assert ledger.status_code == 200
    entry = ledger.json()[0]
    assert entry["movement_type"] == "sale"
    assert entry["quantity_delta"] == -2
    assert entry["reference_type"] == "sale_invoice"
    assert entry["reference_id"] == invoice["id"]

    fetched = client.get(f"/sales/invoices/{invoice['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["invoice_no"] == "0001"

    inter_state = client.post(
        "/sales/invoices",
        json=_payload(
            "sale-req-0002",
            product["id"],
            customer_state="Karnataka",
            **prescriber,
        ),
        headers=headers,
    )
    assert inter_state.status_code == 201, inter_state.text
    interstate_invoice = cast(dict[str, Any], inter_state.json())
    assert interstate_invoice["invoice_no"] == "0002"
    assert interstate_invoice["inter_state"] is True
    assert interstate_invoice["taxable_paise"] == 2679
    assert interstate_invoice["tax_paise"] == 321
    assert interstate_invoice["igst_paise"] == 321
    assert interstate_invoice["cgst_paise"] == 0
    assert interstate_invoice["sgst_paise"] == 0

    above_mrp = client.post(
        "/sales/invoices",
        json=_payload("sale-req-0003", product["id"], unit_price_paise=3001, **prescriber),
        headers=headers,
    )
    assert above_mrp.status_code == 422
    override_missing = client.post(
        "/sales/invoices",
        json=_payload(
            "sale-req-0004", product["id"], line_extra={"batch_id": b2["id"]}, **prescriber
        ),
        headers=headers,
    )
    assert override_missing.status_code == 422
    override = client.post(
        "/sales/invoices",
        json=_payload(
            "sale-req-0005",
            product["id"],
            line_extra={"batch_id": b2["id"], "batch_override_reason": "Doctor asked"},
            **prescriber,
        ),
        headers=headers,
    )
    assert override.status_code == 201, override.text
    override_invoice = cast(dict[str, Any], override.json())
    assert override_invoice["lines"][0]["batch_no"] == "B-2"
    assert override_invoice["lines"][0]["batch_override_reason"] == "Doctor asked"
    assert _batch_qty(client, headers, product["id"], "B-2") == 9

    short_payment = client.post(
        "/sales/invoices",
        json=_payload(
            "sale-req-0006",
            product["id"],
            payments=[{"mode": "cash", "amount_paise": 1000}],
            **prescriber,
        ),
        headers=headers,
    )
    assert short_payment.status_code == 422
    too_many = client.post(
        "/sales/invoices",
        json=_payload("sale-req-0007", product["id"], quantity_base=5, **prescriber),
        headers=headers,
    )
    assert too_many.status_code == 422
    expired_batch = _create_batch(
        client, headers, product["id"], batch_no="B-OLD", expiry="2026-01-01", opening=5
    )
    expired = client.post(
        "/sales/invoices",
        json=_payload(
            "sale-req-0008",
            product["id"],
            line_extra={"batch_id": expired_batch["id"]},
            **prescriber,
        ),
        headers=headers,
    )
    assert expired.status_code == 422

    next_year = client.post(
        "/sales/invoices",
        json=_payload("sale-req-0009", product["id"], sale_date="2027-05-01", **prescriber),
        headers=headers,
    )
    assert next_year.status_code == 201, next_year.text
    assert next_year.json()["invoice_no"] == "0001"
    assert next_year.json()["financial_year"] == "2027-28"

    listed = client.get(
        "/sales/invoices",
        params={"from_date": "2026-12-18", "to_date": "2026-12-18"},
        headers=headers,
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 3
    verify = client.get("/audit/verify", headers=headers)
    assert verify.status_code == 200
    assert verify.json()["valid"] is True


def test_held_bill_flow(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    _seed_rate(client, headers)
    product = _make_product(client, headers, "Cetirizine", "OTC")
    _create_batch(client, headers, product["id"], opening=10)

    held_payload = _payload("hold-0001", product["id"], quantity_base=2)
    held_payload.pop("payments")
    held_payload.pop("request_key")
    created = client.post(
        "/sales/held-bills",
        json={"request_key": "hold-0001", **held_payload},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    bill = cast(dict[str, Any], created.json())
    assert bill["status"] == "held"
    assert bill["invoice_no"] is None
    assert bill["total_paise"] == 6000
    assert bill["payments"] == []

    replay = client.post(
        "/sales/held-bills",
        json={"request_key": "hold-0001", **held_payload},
        headers=headers,
    )
    assert replay.status_code == 201
    assert replay.json()["id"] == bill["id"]
    assert client.get("/sales/invoices", headers=headers).json() == []
    listed = client.get("/sales/held-bills", headers=headers)
    assert [row["id"] for row in listed.json()] == [bill["id"]]

    update_payload = _payload("ignored-key", product["id"], quantity_base=3)
    update_payload.pop("payments")
    update_payload.pop("request_key")
    updated = client.put(
        f"/sales/held-bills/{bill['id']}",
        json={"request_key": "hold-0001", **update_payload},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["total_paise"] == 9000

    finalised = client.post(
        f"/sales/held-bills/{bill['id']}/finalise",
        json={
            "payments": [{"mode": "card", "amount_paise": 9000, "reference": "CARD-1"}],
        },
        headers=headers,
    )
    assert finalised.status_code == 200, finalised.text
    invoice = cast(dict[str, Any], finalised.json())
    assert invoice["status"] == "finalised"
    assert invoice["invoice_no"] == "0001"
    assert invoice["financial_year"] == "2026-27"
    assert invoice["payments"][0]["mode"] == "card"
    assert _batch_qty(client, headers, product["id"], "B-1") == 7

    replay_finalise = client.post(
        f"/sales/held-bills/{bill['id']}/finalise",
        json={"payments": []},
        headers=headers,
    )
    assert replay_finalise.status_code == 200
    assert replay_finalise.json()["id"] == invoice["id"]
    assert _batch_qty(client, headers, product["id"], "B-1") == 7
    assert (
        client.put(
            f"/sales/held-bills/{bill['id']}",
            json={"request_key": "hold-0001", **update_payload},
            headers=headers,
        ).status_code
        == 422
    )
    assert client.delete(f"/sales/held-bills/{bill['id']}", headers=headers).status_code == 422

    second_payload = _payload("hold-0002", product["id"], quantity_base=1)
    second_payload.pop("payments")
    second_payload.pop("request_key")
    second = client.post(
        "/sales/held-bills",
        json={"request_key": "hold-0002", **second_payload},
        headers=headers,
    )
    second_id = second.json()["id"]
    assert client.delete(f"/sales/held-bills/{second_id}", headers=headers).status_code == 204
    assert client.get(f"/sales/invoices/{second_id}", headers=headers).status_code == 404
    assert client.get("/sales/held-bills", headers=headers).json() == []

    entries = client.get("/audit", params={"limit": 200}, headers=headers).json()
    actions = {entry["action"] for entry in entries}
    assert {
        "sale.held",
        "sale.held_updated",
        "sale.held_discarded",
        "sale.finalised",
    } <= actions
    assert client.get("/audit/verify", headers=headers).json()["valid"] is True


def test_discount_supervision_and_h1_register(client: TestClient) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    _seed_rate(client, headers)
    otc = _make_product(client, headers, "Cetirizine", "OTC")
    h1 = _make_product(client, headers, "Azithral 500", "H1")
    x_drug = _make_product(client, headers, "Morphine", "X")
    _create_batch(client, headers, otc["id"], opening=10)
    _create_batch(client, headers, h1["id"], opening=10, mrp=4000)
    _create_batch(client, headers, x_drug["id"], opening=10, mrp=5000)
    _create_user(client, token, "cashier", "Cashier", CASHIER_PASS)
    _create_user(client, token, "pharmacist", "Pharmacist", PHARMACIST_PASS)
    _create_user(client, token, "inventory", "Inventory", INVENTORY_PASS)
    cashier = auth_headers(str(login_json(client, "cashier", CASHIER_PASS)["token"]))
    pharmacist = auth_headers(str(login_json(client, "pharmacist", PHARMACIST_PASS)["token"]))
    inventory = auth_headers(str(login_json(client, "inventory", INVENTORY_PASS)["token"]))

    too_much = client.post(
        "/sales/invoices",
        json=_payload("c-0001", otc["id"], discount_paise=450),
        headers=cashier,
    )
    assert too_much.status_code == 422
    cashier_sale = client.post(
        "/sales/invoices",
        json=_payload("c-0002", otc["id"], discount_paise=300),
        headers=cashier,
    )
    assert cashier_sale.status_code == 201, cashier_sale.text
    cashier_invoice = cast(dict[str, Any], cashier_sale.json())
    assert cashier_invoice["invoice_no"] == "0001"
    assert cashier_invoice["total_paise"] == 2700
    assert cashier_invoice["taxable_paise"] == 2411
    assert cashier_invoice["tax_paise"] == 289
    assert cashier_invoice["cgst_paise"] == 144
    assert cashier_invoice["sgst_paise"] == 145

    pharmacist_sale = client.post(
        "/sales/invoices",
        json=_payload("p-0001", otc["id"], discount_paise=450),
        headers=pharmacist,
    )
    assert pharmacist_sale.status_code == 201, pharmacist_sale.text
    assert pharmacist_sale.json()["total_paise"] == 2550

    assert (
        client.post(
            "/sales/invoices", json=_payload("i-0001", otc["id"]), headers=inventory
        ).status_code
        == 403
    )

    prescription: dict[str, Any] = {
        "customer_name": "Asha",
        "prescriber_name": "Dr Rao",
        "prescriber_reg_no": "TS-999",
    }
    no_prescriber = client.post(
        "/sales/invoices",
        json=_payload(
            "c-0003",
            h1["id"],
            unit_price_paise=4000,
            customer_name="Asha",
            supervisor_username="owner",
            supervisor_password=OWNER_PASS,
        ),
        headers=cashier,
    )
    assert no_prescriber.status_code == 201, no_prescriber.text
    assert no_prescriber.json()["prescriber_name"] is None
    assert no_prescriber.json()["prescriber_reg_no"] is None
    no_supervisor = client.post(
        "/sales/invoices",
        json=_payload("c-0004", h1["id"], unit_price_paise=4000, **prescription),
        headers=cashier,
    )
    assert no_supervisor.status_code == 201, no_supervisor.text
    assert no_supervisor.json()["supervisor_username"] is None
    wrong_supervisor = client.post(
        "/sales/invoices",
        json=_payload(
            "c-0005",
            h1["id"],
            unit_price_paise=4000,
            supervisor_username="owner",
            supervisor_password="wrong-password",
            **prescription,
        ),
        headers=cashier,
    )
    assert wrong_supervisor.status_code == 422
    self_supervisor = client.post(
        "/sales/invoices",
        json=_payload(
            "c-0006",
            h1["id"],
            unit_price_paise=4000,
            supervisor_username="cashier",
            supervisor_password=CASHIER_PASS,
            **prescription,
        ),
        headers=cashier,
    )
    assert self_supervisor.status_code == 422
    supervised = client.post(
        "/sales/invoices",
        json=_payload(
            "c-0007",
            h1["id"],
            unit_price_paise=4000,
            supervisor_username="owner",
            supervisor_password=OWNER_PASS,
            **prescription,
        ),
        headers=cashier,
    )
    assert supervised.status_code == 201, supervised.text
    h1_invoice = cast(dict[str, Any], supervised.json())
    assert h1_invoice["invoice_no"] == "0005"
    assert h1_invoice["supervisor_username"] == "owner"
    assert h1_invoice["total_paise"] == 4000
    assert h1_invoice["taxable_paise"] == 3571
    assert h1_invoice["cgst_paise"] == 214
    assert h1_invoice["sgst_paise"] == 215

    no_patient = client.post(
        "/sales/invoices",
        json=_payload(
            "c-0008",
            h1["id"],
            unit_price_paise=4000,
            prescriber_name="Dr Rao",
            prescriber_reg_no="TS-999",
            supervisor_username="owner",
            supervisor_password=OWNER_PASS,
        ),
        headers=cashier,
    )
    assert no_patient.status_code == 422

    register = client.get(
        "/sales/h1-register",
        params={"from_date": "2026-04-01", "to_date": "2027-03-31"},
        headers=cashier,
    )
    assert register.status_code == 200
    rows = cast(list[dict[str, Any]], register.json())
    assert len(rows) == 3
    row = next(item for item in rows if item["invoice_no"] == h1_invoice["invoice_no"])
    assert row["product_name"] == "Azithral 500"
    assert row["batch_no"] == "B-1"
    assert row["quantity_base"] == 1
    assert row["patient_name"] == "Asha"
    assert row["prescriber_name"] == "Dr Rao"
    assert row["prescriber_reg_no"] == "TS-999"

    x_without_patient = client.post(
        "/sales/invoices",
        json=_payload(
            "c-0009",
            x_drug["id"],
            unit_price_paise=5000,
            prescriber_name="Dr Rao",
            prescriber_reg_no="TS-999",
            supervisor_username="owner",
            supervisor_password=OWNER_PASS,
        ),
        headers=cashier,
    )
    assert x_without_patient.status_code == 422
    x_sale = client.post(
        "/sales/invoices",
        json=_payload(
            "c-0010",
            x_drug["id"],
            unit_price_paise=5000,
            customer_name="Mohan",
            prescriber_name="Dr Rao",
            prescriber_reg_no="TS-999",
            supervisor_username="owner",
            supervisor_password=OWNER_PASS,
        ),
        headers=cashier,
    )
    assert x_sale.status_code == 201, x_sale.text

    owner_discount = client.post(
        "/sales/invoices",
        json=_payload("o-0001", otc["id"], discount_paise=1500),
        headers=headers,
    )
    assert owner_discount.status_code == 201, owner_discount.text
    assert owner_discount.json()["total_paise"] == 1500

    assert client.get("/sales/invoices").status_code == 401
    assert client.get("/sales/invoices", headers=cashier).status_code == 200
    assert client.get("/sales/h1-register", headers=cashier).status_code == 200
    assert client.get("/audit/verify", headers=headers).json()["valid"] is True
