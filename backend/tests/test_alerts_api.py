from datetime import date, timedelta
from typing import Any, cast

from fastapi.testclient import TestClient

from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner


def _seed_product(client: TestClient, headers: dict[str, str], name: str = "Paracetamol") -> str:
    rate = client.post(
        "/catalogue/tax-rates",
        json={"name": "GST 12%", "rate_basis_points": 1200, "effective_from": "2020-01-01"},
        headers=headers,
    )
    assert rate.status_code in (201, 422), rate.text
    product = client.post(
        "/catalogue/products",
        json={
            "name": name,
            "product_type": "other",
            "base_unit": "tablet",
            "hsn_code": "3004",
            "gst_rate_basis_points": 1200,
            "salts": [],
            "pack_units": [],
        },
        headers=headers,
    )
    assert product.status_code == 201, product.text
    return str(product.json()["id"])


def _batch(
    client: TestClient,
    headers: dict[str, str],
    product_id: str,
    batch_no: str,
    expiry: str,
    qty: int,
) -> dict[str, Any]:
    response = client.post(
        "/stock/batches",
        json={
            "product_id": product_id,
            "batch_no": batch_no,
            "expiry_date": expiry,
            "mrp_paise": 3000,
            "purchase_rate_paise": 1800,
            "opening_qty_base": qty,
            "rack": "R1",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return cast(dict[str, Any], response.json())


def test_alerts_api(client: TestClient) -> None:
    setup_owner(client)
    token = str(login_json(client, "owner", OWNER_PASS)["token"])
    headers = auth_headers(token)
    product_id = _seed_product(client, headers)
    sparse_id = _seed_product(client, headers, "Zinc Tablets")
    today = date(2026, 12, 19)
    _batch(client, headers, product_id, "EXP-1", "2026-12-01", 1)
    _batch(client, headers, product_id, "D30", (today + timedelta(days=20)).isoformat(), 1)
    _batch(client, headers, product_id, "D60", (today + timedelta(days=45)).isoformat(), 1)
    _batch(client, headers, product_id, "D90", (today + timedelta(days=80)).isoformat(), 1)
    _batch(client, headers, product_id, "FAR", "2028-01-01", 1)

    assert client.get("/alerts").status_code == 401
    response = client.get("/alerts", params={"as_of": today.isoformat()}, headers=headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["as_of"] == "2026-12-19"
    assert data["low_stock_threshold_base"] == 10
    low_names = {row["product_name"] for row in data["low_stock"]}
    assert low_names == {"Paracetamol", "Zinc Tablets"}
    zinc = next(row for row in data["low_stock"] if row["product_name"] == "Zinc Tablets")
    assert zinc["total_qty_base"] == 0
    assert [row["batch_no"] for row in data["expired"]] == ["EXP-1"]
    assert data["expired"][0]["days_left"] < 0
    assert [row["batch_no"] for row in data["expiring_30"]] == ["D30"]
    assert [row["batch_no"] for row in data["expiring_60"]] == ["D60"]
    assert [row["batch_no"] for row in data["expiring_90"]] == ["D90"]
    assert data["non_moving"] == []
    assert sparse_id

    later = (today + timedelta(days=190)).isoformat()
    aged = client.get("/alerts", params={"as_of": later}, headers=headers).json()
    buckets = {row["batch_no"]: row["bucket"] for row in aged["non_moving"]}
    assert buckets["FAR"] == "over_180"
    assert "D90" not in buckets or buckets["D90"] == "over_180"
    mid = (today + timedelta(days=100)).isoformat()
    mid_rows = client.get("/alerts", params={"as_of": mid}, headers=headers).json()
    assert {row["batch_no"] for row in mid_rows["non_moving"]} == {"FAR"} or all(
        row["bucket"] in {"over_90", "over_180"} for row in mid_rows["non_moving"]
    )

    bad = client.get("/alerts", params={"as_of": "not-a-date"}, headers=headers)
    assert bad.status_code == 422
