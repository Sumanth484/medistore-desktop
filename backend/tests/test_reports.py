from typing import Any

from fastapi.testclient import TestClient

from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

MANAGER_PASS = "manager-pass-1"
CASHIER_PASS = "cashier-pass-1"


def _token(client: TestClient, username: str, password: str) -> dict[str, str]:
    return auth_headers(str(login_json(client, username, password)["token"]))


def _create_user(
    client: TestClient, headers: dict[str, str], username: str, role: str, pw: str
) -> None:
    response = client.post(
        "/users",
        json={"username": username, "full_name": username.title(), "password": pw, "role": role},
        headers=headers,
    )
    assert response.status_code == 201, response.text


def _seed_sales_data(client: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    rate = client.post(
        "/catalogue/tax-rates",
        json={"name": "GST 12%", "rate_basis_points": 1200, "effective_from": "2020-01-01"},
        headers=headers,
    )
    assert rate.status_code in (201, 422), rate.text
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
    product_id = str(product.json()["id"])
    opening = client.post(
        "/stock/batches",
        json={
            "product_id": product_id,
            "batch_no": "R-1",
            "expiry_date": "2027-12-31",
            "mrp_paise": 3000,
            "purchase_rate_paise": 1800,
            "opening_qty_base": 20,
            "rack": "R1",
        },
        headers=headers,
    )
    assert opening.status_code == 201, opening.text
    supplier = client.post("/suppliers", json={"name": "Med Supply Co"}, headers=headers).json()
    purchase = client.post(
        "/purchases/invoices",
        json={
            "supplier_id": supplier["id"],
            "supplier_invoice_no": "SINV-R1",
            "invoice_date": "2026-12-01",
            "lines": [
                {
                    "product_id": product_id,
                    "batch_no": "P-1",
                    "expiry_date": "2028-06-30",
                    "mrp_paise": 3200,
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
    sale = client.post(
        "/sales/invoices",
        json={
            "request_key": "rep-sale-1",
            "sale_date": "2026-12-18",
            "lines": [
                {
                    "product_id": product_id,
                    "quantity_base": 1,
                    "unit_price_paise": 3000,
                    "discount_paise": 0,
                }
            ],
            "payments": [{"mode": "cash", "amount_paise": 3000}],
        },
        headers=headers,
    )
    assert sale.status_code == 201, sale.text
    shift = client.post(
        "/cash-shifts",
        json={"counter_name": "Main", "opening_float_paise": 5000},
        headers=headers,
    )
    assert shift.status_code == 201, shift.text
    expense = client.post(
        f"/cash-shifts/{shift.json()['id']}/movements",
        json={
            "movement_type": "expense",
            "amount_paise": 100,
            "reason": "Cleaning",
            "reference": None,
        },
        headers=headers,
    )
    assert expense.status_code == 201, expense.text
    return {"product_id": product_id, "purchase": purchase.json(), "sale": sale.json()}


def test_reports_and_exports(client: TestClient) -> None:
    setup_owner(client)
    owner = _token(client, "owner", OWNER_PASS)
    _create_user(client, owner, "manager", "Manager", MANAGER_PASS)
    _create_user(client, owner, "cashier", "Cashier", CASHIER_PASS)
    manager = _token(client, "manager", MANAGER_PASS)
    cashier = _token(client, "cashier", CASHIER_PASS)
    seed = _seed_sales_data(client, owner)
    assert seed["product_id"]

    assert client.get("/reports/sales-summary").status_code == 401
    params = {"from_date": "2026-12-01", "to_date": "2026-12-31"}
    sales = client.get("/reports/sales-summary", params=params, headers=cashier).json()
    assert sales["invoice_count"] == 1
    assert sales["gross_paise"] == 3000
    assert sales["taxable_paise"] == 2679
    assert sales["tax_paise"] == 321
    assert sales["cgst_paise"] + sales["sgst_paise"] == 321
    assert sales["total_paise"] == 3000
    assert sales["paid_paise"] == 3000
    assert sales["credit_paise"] == 0
    assert sales["return_count"] == 0

    purchases = client.get("/reports/purchases-summary", params=params, headers=cashier).json()
    assert purchases["invoice_count"] == 1
    assert purchases["subtotal_paise"] == 18000
    assert purchases["tax_paise"] == 2160
    assert purchases["total_paise"] == 20160
    assert purchases["net_purchase_paise"] == 20160

    gst = client.get("/reports/gst-summary", params=params, headers=owner).json()
    assert gst["output_tax_paise"] == 321
    assert gst["input_tax_paise"] == 2160
    assert gst["net_tax_paise"] == -1839
    assert gst["output_rows"][0]["rate_basis_points"] == 1200
    assert gst["output_rows"][0]["taxable_paise"] == 2679

    assert client.get("/reports/profit", params=params, headers=cashier).status_code == 403
    profit = client.get("/reports/profit", params=params, headers=manager).json()
    assert profit["sales_taxable_paise"] == 2679
    assert profit["net_revenue_paise"] == 2679
    assert profit["cost_of_goods_sold_paise"] == 1800
    assert profit["gross_profit_paise"] == 879
    assert profit["expenses_paise"] == 100
    assert profit["net_profit_paise"] == 779

    valuation = client.get(
        "/reports/stock-valuation", params={"as_of": "2026-12-19"}, headers=manager
    ).json()
    assert valuation["total_qty_base"] == 29
    assert valuation["total_value_paise"] == 54360
    assert client.get("/reports/stock-valuation", headers=cashier).status_code == 403

    staff = client.get("/reports/staff-sales", params=params, headers=cashier).json()
    assert len(staff) == 1
    assert staff[0]["username"] == "owner"
    assert staff[0]["invoice_count"] == 1
    assert staff[0]["total_paise"] == 3000

    bad_range = client.get(
        "/reports/sales-summary",
        params={"from_date": "2026-12-31", "to_date": "2026-12-01"},
        headers=owner,
    )
    assert bad_range.status_code == 422

    csv_export = client.get("/reports/sales-summary/export", params=params, headers=cashier)
    assert csv_export.status_code == 200
    assert csv_export.headers["content-type"].startswith("text/csv")
    assert "sales-summary-" in csv_export.headers["content-disposition"]
    assert "Finalised invoices,1" in csv_export.text
    assert "Total (INR),30.00" in csv_export.text

    xlsx_export = client.get(
        "/reports/gst-summary/export",
        params={**params, "format": "xlsx"},
        headers=owner,
    )
    assert xlsx_export.status_code == 200
    assert xlsx_export.content.startswith(b"PK")
    assert "spreadsheetml" in xlsx_export.headers["content-type"]

    pdf_export = client.get(
        "/reports/stock-valuation/export",
        params={"format": "pdf"},
        headers=manager,
    )
    assert pdf_export.status_code == 200
    assert pdf_export.content.startswith(b"%PDF-1.4")
    assert pdf_export.headers["content-type"] == "application/pdf"

    denied = client.get("/reports/profit/export", params={"format": "csv"}, headers=cashier)
    assert denied.status_code == 403
    unknown = client.get("/reports/unknown/export", headers=owner)
    assert unknown.status_code == 404
    bad_format = client.get(
        "/reports/sales-summary/export", params={"format": "docx"}, headers=owner
    )
    assert bad_format.status_code == 422
