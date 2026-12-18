from typing import Any

from fastapi.testclient import TestClient

from app.audit.service import (
    ACTION_NUMBER_SERIES_CREATED,
    ACTION_PRODUCT_CREATED,
    ACTION_TAX_RATE_CREATED,
)
from app.domain.number_series import current_financial_year
from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

CASHIER_PASS = "cashier-pass-1"
MANAGER_PASS = "manager-pass-1"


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


def _seed_catalogue(client: TestClient, token: str) -> dict[str, Any]:
    rate = client.post(
        "/catalogue/tax-rates",
        json={
            "name": "GST 12%",
            "rate_basis_points": 1200,
            "effective_from": "2020-01-01",
        },
        headers=auth_headers(token),
    )
    assert rate.status_code == 201, rate.text
    manufacturer = client.post(
        "/catalogue/manufacturers", json={"name": "Cipla"}, headers=auth_headers(token)
    )
    assert manufacturer.status_code == 201
    salt = client.post(
        "/catalogue/salts", json={"name": "Paracetamol"}, headers=auth_headers(token)
    )
    assert salt.status_code == 201
    return {
        "rate": rate.json(),
        "manufacturer": manufacturer.json(),
        "salt": salt.json(),
    }


def _product_payload(seeded: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Dolo 650",
        "product_type": "medicine",
        "manufacturer_id": seeded["manufacturer"]["id"],
        "base_unit": "tablet",
        "hsn_code": "30049099",
        "schedule": "H",
        "gst_rate_basis_points": 1200,
        "salts": [{"salt_id": seeded["salt"]["id"], "strength": "650 mg"}],
        "pack_units": [
            {"name": "strip", "factor": 10, "barcode": "8901234567890"},
            {"name": "box", "factor": 100},
        ],
    }
    payload.update(overrides)
    return payload


def test_catalogue_api_flow(client: TestClient) -> None:
    token = _owner_token(client)
    seeded = _seed_catalogue(client, token)
    headers = auth_headers(token)

    created = client.post("/catalogue/products", json=_product_payload(seeded), headers=headers)
    assert created.status_code == 201, created.text
    product = created.json()
    assert product["name"] == "Dolo 650"
    assert product["manufacturer_name"] == "Cipla"
    assert product["salts"] == [
        {
            "salt_id": seeded["salt"]["id"],
            "salt_name": "Paracetamol",
            "strength": "650 mg",
        }
    ]
    assert [pack["name"] for pack in product["pack_units"]] == ["box", "strip"]
    assert product["gst_rate_basis_points"] == 1200

    invalid = client.post(
        "/catalogue/products", json=_product_payload(seeded, schedule=None), headers=headers
    )
    assert invalid.status_code == 422
    bad_rate = client.post(
        "/catalogue/products",
        json=_product_payload(seeded, gst_rate_basis_points=1800),
        headers=headers,
    )
    assert bad_rate.status_code == 422
    overlap = client.post(
        "/catalogue/tax-rates",
        json={
            "name": "GST 12% again",
            "rate_basis_points": 1200,
            "effective_from": "2021-01-01",
        },
        headers=headers,
    )
    assert overlap.status_code == 422

    listed = client.get("/catalogue/products", params={"search": "dolo"}, headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [product["id"]]
    fetched = client.get(f"/catalogue/products/{product['id']}", headers=headers)
    assert fetched.status_code == 200
    duplicates = client.get(
        "/catalogue/products/duplicate-check", params={"name": "dolo"}, headers=headers
    )
    assert duplicates.status_code == 200
    assert [item["name"] for item in duplicates.json()] == ["Dolo 650"]
    lookup = client.get("/catalogue/barcode/8901234567890", headers=headers)
    assert lookup.status_code == 200
    assert lookup.json()["product"]["id"] == product["id"]
    assert lookup.json()["pack_unit"]["name"] == "strip"
    assert client.get("/catalogue/barcode/000000", headers=headers).status_code == 404

    patched = client.patch(
        f"/catalogue/products/{product['id']}",
        json={"name": "Dolo 650mg", "schedule": "X"},
        headers=headers,
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Dolo 650mg"
    assert patched.json()["schedule"] == "X"

    added_pack = client.post(
        f"/catalogue/products/{product['id']}/pack-units",
        json={"name": "jar", "factor": 200},
        headers=headers,
    )
    assert added_pack.status_code == 201
    pack_id = added_pack.json()["id"]
    patched_pack = client.patch(
        f"/catalogue/pack-units/{pack_id}",
        json={"barcode": "777888", "factor": 250},
        headers=headers,
    )
    assert patched_pack.status_code == 200
    assert patched_pack.json()["barcode"] == "777888"
    assert client.delete(f"/catalogue/pack-units/{pack_id}", headers=headers).status_code == 204

    rates = client.get("/catalogue/tax-rates", headers=headers)
    assert rates.status_code == 200
    assert len(rates.json()) == 1
    manufacturers = client.get("/catalogue/manufacturers", headers=headers)
    assert manufacturers.status_code == 200
    salts = client.get("/catalogue/salts", headers=headers)
    assert salts.status_code == 200

    verify = client.get("/audit/verify", headers=headers)
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    audit_entries = client.get("/audit", params={"limit": 200}, headers=headers).json()
    actions = {entry["action"] for entry in audit_entries}
    assert {
        ACTION_TAX_RATE_CREATED,
        ACTION_PRODUCT_CREATED,
        "pack_unit.created",
        "pack_unit.deleted",
    } <= actions


def test_catalogue_permissions(client: TestClient) -> None:
    token = _owner_token(client)
    seeded = _seed_catalogue(client, token)
    _create_user(client, token, "manager", "Manager", MANAGER_PASS)
    _create_user(client, token, "cashier", "Cashier", CASHIER_PASS)
    manager_token = login_json(client, "manager", MANAGER_PASS)["token"]
    cashier_token = login_json(client, "cashier", CASHIER_PASS)["token"]

    assert client.get("/catalogue/products").status_code == 401
    assert client.get("/catalogue/products", headers=auth_headers(cashier_token)).status_code == 200
    assert (
        client.post(
            "/catalogue/products",
            json=_product_payload(seeded),
            headers=auth_headers(cashier_token),
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/catalogue/salts", json={"name": "Ibuprofen"}, headers=auth_headers(cashier_token)
        ).status_code
        == 403
    )
    manager_product = client.post(
        "/catalogue/products",
        json=_product_payload(seeded, name="Manager Med"),
        headers=auth_headers(manager_token),
    )
    assert manager_product.status_code == 201, manager_product.text
    assert (
        client.post(
            "/catalogue/tax-rates",
            json={
                "name": "GST 5%",
                "rate_basis_points": 500,
                "effective_from": "2020-01-01",
            },
            headers=auth_headers(manager_token),
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/catalogue/number-series",
            json={"doc_type": "sale_invoice"},
            headers=auth_headers(manager_token),
        ).status_code
        == 403
    )
    assert (
        client.get("/catalogue/tax-rates", headers=auth_headers(cashier_token)).status_code == 200
    )


def test_number_series_api(client: TestClient) -> None:
    token = _owner_token(client)
    _create_user(client, token, "cashier", "Cashier", CASHIER_PASS)
    headers = auth_headers(token)
    created = client.post(
        "/catalogue/number-series",
        json={"doc_type": "sale_invoice", "prefix": "INV/"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    series = created.json()
    assert series["financial_year"] == current_financial_year()
    assert series["next_number"] == 1
    duplicate = client.post(
        "/catalogue/number-series",
        json={"doc_type": "sale_invoice", "financial_year": series["financial_year"]},
        headers=headers,
    )
    assert duplicate.status_code == 422
    patched = client.patch(
        f"/catalogue/number-series/{series['id']}",
        json={"width": 6, "next_number": 2},
        headers=headers,
    )
    assert patched.status_code == 200
    assert patched.json()["width"] == 6
    assert patched.json()["next_number"] == 2
    backwards = client.patch(
        f"/catalogue/number-series/{series['id']}", json={"next_number": 1}, headers=headers
    )
    assert backwards.status_code == 422
    cashier_token = login_json(client, "cashier", CASHIER_PASS)["token"]
    listed = client.get(
        "/catalogue/number-series",
        params={"doc_type": "sale_invoice"},
        headers=auth_headers(cashier_token),
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [series["id"]]
    verify = client.get("/audit/verify", headers=headers)
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    entries = client.get("/audit", params={"limit": 100}, headers=headers).json()
    assert ACTION_NUMBER_SERIES_CREATED in {entry["action"] for entry in entries}
