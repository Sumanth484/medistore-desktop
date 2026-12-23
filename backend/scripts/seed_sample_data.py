"""Add realistic sample data to the Medistore database through the local API.

Run from the ``backend`` folder:

    uv run --frozen python scripts/seed_sample_data.py

The script uses the same data folder as the app (``%PROGRAMDATA%\\Medistore``
on Windows, or ``MEDISTORE_DATA_DIR`` when set). It stops without changes when
the database already has products. Every record goes through the normal
services, so stock ledgers, credit ledgers and the audit chain stay valid.
"""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.clock import utc_now
from app.common.security import hash_session_token, new_session_token
from app.config import Settings
from app.db.models import Role, User, UserSession
from app.main import create_app

OWNER_ROLE = "Owner"
SAMPLE_PASSWORD = "Sample@1234"

MANAGER = ("priya", "Priya Sharma", "Manager")
PHARMACIST = ("arjun", "Arjun Reddy", "Pharmacist")
CASHIER = ("neha", "Neha Patel", "Cashier")
INVENTORY = ("vikram", "Vikram Singh", "Inventory")


def _expect(response: Any, expected: int | tuple[int, ...] = (200, 201)) -> Any:
    allowed = expected if isinstance(expected, tuple) else (expected,)
    if response.status_code not in allowed:
        raise SystemExit(
            f"[FAIL] {response.request.method} {response.request.url.path} "
            f"returned {response.status_code}: {response.text}"
        )
    if response.status_code == 204 or not response.content:
        return None
    return response.json()


class Api:
    """Small wrapper that adds the bearer token and checks each status code."""

    def __init__(self, client: TestClient, token: str) -> None:
        self.client = client
        self.headers = {"Authorization": f"Bearer {token}"}

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return _expect(self.client.get(path, params=params, headers=self.headers))

    def post(self, path: str, body: dict[str, Any] | None = None, ok: int = 201) -> Any:
        return _expect(self.client.post(path, json=body or {}, headers=self.headers), ok)

    def put(self, path: str, body: dict[str, Any], ok: int = 200) -> Any:
        return _expect(self.client.put(path, json=body, headers=self.headers), ok)

    def patch(self, path: str, body: dict[str, Any], ok: int = 200) -> Any:
        return _expect(self.client.patch(path, json=body, headers=self.headers), ok)

    def delete(self, path: str) -> None:
        _expect(self.client.delete(path, headers=self.headers), 204)


def _create_owner_session(engine: Any) -> tuple[str, Any]:
    """Open a short-lived Owner session so the script needs no Owner password."""
    with Session(engine) as db:
        owner = db.scalar(
            select(User)
            .join(Role, User.role_id == Role.id)
            .where(Role.name == OWNER_ROLE, User.is_active.is_(True))
            .order_by(User.created_at)
        )
        if owner is None:
            raise SystemExit("No active Owner account found. Finish setup first.")
        token = new_session_token()
        now = utc_now()
        row = UserSession(
            user_id=owner.id,
            token_hash=hash_session_token(token),
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(hours=12),
        )
        db.add(row)
        db.commit()
        return token, row.id


def _seed_settings(owner: Api) -> None:
    owner.put(
        "/settings/shop_profile",
        {
            "shop_name": "Sri Sai Medical Store",
            "address_line1": "12-3-45, Main Road",
            "address_line2": "Kukatpally",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "500072",
            "phone": "04023456789",
            "email": "srisaimedical@gmail.com",
        },
    )
    owner.put("/settings/gst", {"gstin": "36ABCDE1234F1Z5"})
    owner.put(
        "/settings/drug_licences",
        {
            "retail_licence_number": "TS/RL/2024/12345",
            "retail_valid_until": "2028-12-31",
            "wholesale_licence_number": "TS/WL/2024/67890",
            "wholesale_valid_until": "2028-12-31",
        },
    )
    owner.put(
        "/settings/invoice_layout",
        {
            "paper_size": "A4",
            "copies": 2,
            "header_note": "Tax invoice. Goods once sold will not be taken back.",
            "footer_note": "Get well soon. Thank you for choosing Sri Sai Medical Store.",
            "show_gstin": True,
            "show_drug_licences": True,
            "show_prescriber": True,
            "show_batch_expiry": True,
        },
    )
    owner.put(
        "/settings/printers",
        {
            "invoice_printer": "Epson TM-T82",
            "report_printer": "HP LaserJet M1005",
            "label_printer": "Zebra GK420d",
        },
    )
    owner.put(
        "/settings/backup_targets",
        {
            "local_folder": "C:\\ProgramData\\Medistore\\backups\\external",
            "usb_folder": "",
            "cloud_folder": "",
        },
    )
    print("[OK] Shop settings saved")


def _seed_catalogue(owner: Api) -> dict[str, str]:
    existing_rates = {row["name"] for row in owner.get("/catalogue/tax-rates")}
    for name, rate, start, end in (
        ("GST 0%", 0, "2020-01-01", "2024-03-31"),
        ("GST 5%", 500, "2020-01-01", None),
        ("GST 12%", 1200, "2020-01-01", None),
        ("GST 18%", 1800, "2020-01-01", None),
    ):
        body: dict[str, Any] = {
            "name": name,
            "rate_basis_points": rate,
            "effective_from": start,
        }
        if end is not None:
            body["effective_to"] = end
        if name not in existing_rates:
            owner.post("/catalogue/tax-rates", body)

    manufacturers = {row["name"]: row["id"] for row in owner.get("/catalogue/manufacturers")}
    for name in (
        "Cipla",
        "Alembic Pharma",
        "Sun Pharma",
        "Dr Reddy's Labs",
        "FDC Ltd",
        "Abbott India",
    ):
        if name not in manufacturers:
            manufacturers[name] = owner.post("/catalogue/manufacturers", {"name": name})["id"]

    salts = {row["name"]: row["id"] for row in owner.get("/catalogue/salts")}
    for name in (
        "Paracetamol",
        "Azithromycin",
        "Morphine",
        "Cetirizine",
        "Sodium chloride",
        "Potassium chloride",
        "Glucose",
        "Ascorbic Acid",
    ):
        if name not in salts:
            salts[name] = owner.post("/catalogue/salts", {"name": name})["id"]

    products: dict[str, str] = {row["name"]: row["id"] for row in owner.get("/catalogue/products")}

    def add_product(body: dict[str, Any]) -> None:
        if body["name"] in products:
            return
        created = owner.post("/catalogue/products", body)
        products[body["name"]] = created["id"]

    add_product(
        {
            "name": "Dolo 650",
            "product_type": "medicine",
            "manufacturer_id": manufacturers["Cipla"],
            "base_unit": "tablet",
            "hsn_code": "30049099",
            "schedule": "H",
            "gst_rate_basis_points": 1200,
            "salts": [{"salt_id": salts["Paracetamol"], "strength": "650 mg"}],
            "pack_units": [
                {"name": "strip", "factor": 10, "barcode": "8901234500017"},
                {"name": "box", "factor": 100, "barcode": "8901234500024"},
            ],
        }
    )
    add_product(
        {
            "name": "Azithral 500",
            "product_type": "medicine",
            "manufacturer_id": manufacturers["Alembic Pharma"],
            "base_unit": "tablet",
            "hsn_code": "30049099",
            "schedule": "H1",
            "gst_rate_basis_points": 1200,
            "salts": [{"salt_id": salts["Azithromycin"], "strength": "500 mg"}],
            "pack_units": [
                {"name": "strip", "factor": 3, "barcode": "8901234500031"},
                {"name": "box", "factor": 30, "barcode": "8901234500048"},
            ],
        }
    )
    add_product(
        {
            "name": "Morphine 10 mg",
            "product_type": "medicine",
            "manufacturer_id": manufacturers["Sun Pharma"],
            "base_unit": "tablet",
            "hsn_code": "30049099",
            "schedule": "X",
            "gst_rate_basis_points": 1200,
            "salts": [{"salt_id": salts["Morphine"], "strength": "10 mg"}],
            "pack_units": [{"name": "strip", "factor": 10, "barcode": "8901234500055"}],
        }
    )
    add_product(
        {
            "name": "Cetirizine 10",
            "product_type": "medicine",
            "manufacturer_id": manufacturers["Dr Reddy's Labs"],
            "base_unit": "tablet",
            "hsn_code": "30049099",
            "schedule": "OTC",
            "gst_rate_basis_points": 500,
            "salts": [{"salt_id": salts["Cetirizine"], "strength": "10 mg"}],
            "pack_units": [
                {"name": "strip", "factor": 10, "barcode": "8901234500062"},
                {"name": "box", "factor": 100, "barcode": "8901234500079"},
            ],
        }
    )
    add_product(
        {
            "name": "ORS Powder",
            "product_type": "medicine",
            "manufacturer_id": manufacturers["FDC Ltd"],
            "base_unit": "sachet",
            "hsn_code": "30049099",
            "schedule": "OTC",
            "gst_rate_basis_points": 500,
            "salts": [
                {"salt_id": salts["Sodium chloride"], "strength": "0.26 g"},
                {"salt_id": salts["Potassium chloride"], "strength": "0.15 g"},
                {"salt_id": salts["Glucose"], "strength": "2.7 g"},
            ],
            "pack_units": [
                {"name": "sachet", "factor": 1, "barcode": "8901234500086"},
                {"name": "box", "factor": 10, "barcode": "8901234500093"},
            ],
        }
    )
    add_product(
        {
            "name": "Surgical Gloves",
            "product_type": "other",
            "manufacturer_id": None,
            "base_unit": "piece",
            "hsn_code": "4015",
            "schedule": None,
            "gst_rate_basis_points": 500,
            "salts": [],
            "pack_units": [
                {"name": "pair", "factor": 2, "barcode": "8901234500109"},
                {"name": "box", "factor": 100, "barcode": "8901234500116"},
            ],
        }
    )
    add_product(
        {
            "name": "Vitamin C 500",
            "product_type": "medicine",
            "manufacturer_id": manufacturers["Abbott India"],
            "base_unit": "tablet",
            "hsn_code": "30049099",
            "schedule": "OTC",
            "gst_rate_basis_points": 1800,
            "salts": [{"salt_id": salts["Ascorbic Acid"], "strength": "500 mg"}],
            "pack_units": [{"name": "strip", "factor": 10, "barcode": "8901234500123"}],
        }
    )
    print(f"[OK] Catalogue ready: {len(products)} products")
    return products


def _seed_users(owner: Api, client: TestClient) -> dict[str, Api]:
    """Create staff accounts, sign each one in and return an API client for each."""
    apis: dict[str, Api] = {}
    existing = {row["username"] for row in owner.get("/users")}
    for username, full_name, role in (MANAGER, PHARMACIST, CASHIER, INVENTORY):
        if username not in existing:
            owner.post(
                "/users",
                {
                    "username": username,
                    "full_name": full_name,
                    "password": SAMPLE_PASSWORD,
                    "role": role,
                    "must_change_password": False,
                },
            )
        login = _expect(
            client.post("/auth/login", json={"username": username, "password": SAMPLE_PASSWORD})
        )
        apis[username] = Api(client, login["token"])
    print("[OK] Staff users created and signed in")
    return apis


def _seed_suppliers(owner: Api) -> dict[str, dict[str, Any]]:
    suppliers = {row["name"]: row for row in owner.get("/suppliers")}
    for body in (
        {
            "name": "MedPlus Distributors",
            "phone": "9876543210",
            "gstin": "36ABCDE1234F1Z5",
            "address": "Plot 12, Kukatpally Industrial Area, Hyderabad, Telangana 500072",
        },
        {
            "name": "Sri Venkateswara Pharma Agencies",
            "phone": "9123456780",
            "gstin": "36XYZAB5678C1Z9",
            "address": "4-1-88, Begum Bazar, Hyderabad, Telangana 500012",
        },
        {
            "name": "Local Surgical Supplies",
            "phone": "9000012345",
            "gstin": None,
            "address": "Shop 4, Secunderabad, Telangana 500003",
        },
    ):
        if body["name"] in suppliers:
            continue
        created = owner.post("/suppliers", body)
        suppliers[body["name"]] = created
    return suppliers


def _batch_id(api: Api, batch_no: str) -> str:
    rows = api.get("/stock/batches", params={"search": batch_no})
    for row in rows:
        if row["batch_no"] == batch_no:
            return str(row["id"])
    raise SystemExit(f"Batch {batch_no} not found")


def _seed_stock(
    owner: Api, products: dict[str, str], suppliers: dict[str, dict[str, Any]], inventory: Api
) -> dict[str, Any]:
    known_batches = {(row["product_id"], row["batch_no"]) for row in owner.get("/stock/batches")}
    # Opening stock batches.
    for product, batch_no, expiry, mrp, rate, qty, rack in (
        ("Dolo 650", "DOL-OPEN", "2027-10-31", 350, 220, 10, "A1"),
        ("Cetirizine 10", "CET-OLD", "2027-01-20", 250, 150, 12, "B2"),
        ("Cetirizine 10", "CET-EXP", "2026-11-30", 250, 150, 5, "B2"),
        ("Surgical Gloves", "GLV-OPEN", "2029-06-30", 1200, 700, 12, "C1"),
        ("Surgical Gloves", "GLV-DMG", "2029-06-30", 1200, 700, 5, "C1"),
    ):
        if (products[product], batch_no) in known_batches:
            continue
        owner.post(
            "/stock/batches",
            {
                "product_id": products[product],
                "batch_no": batch_no,
                "expiry_date": expiry,
                "mrp_paise": mrp,
                "purchase_rate_paise": rate,
                "opening_qty_base": qty,
                "rack": rack,
            },
        )

    existing_invoices = {
        row["supplier_invoice_no"]: row for row in owner.get("/purchases/invoices")
    }

    def ensure_invoice(api: Api, body: dict[str, Any]) -> dict[str, Any]:
        cached = existing_invoices.get(body["supplier_invoice_no"])
        if cached is not None:
            return cached
        created: dict[str, Any] = api.post("/purchases/invoices", body)
        existing_invoices[body["supplier_invoice_no"]] = created
        return created

    # Purchase invoice 1 from MedPlus Distributors.
    purchase1 = ensure_invoice(
        owner,
        {
            "supplier_id": suppliers["MedPlus Distributors"]["id"],
            "supplier_invoice_no": "MP-2026-0912",
            "invoice_date": "2026-12-01",
            "lines": [
                {
                    "product_id": products["Dolo 650"],
                    "batch_no": "DOL-2601",
                    "expiry_date": "2028-04-30",
                    "mrp_paise": 350,
                    "quantity_base": 100,
                    "free_qty_base": 10,
                    "purchase_rate_paise": 220,
                    "gst_rate_basis_points": 1200,
                },
                {
                    "product_id": products["Cetirizine 10"],
                    "batch_no": "CET-2601",
                    "expiry_date": "2027-11-30",
                    "mrp_paise": 250,
                    "quantity_base": 60,
                    "free_qty_base": 0,
                    "purchase_rate_paise": 150,
                    "gst_rate_basis_points": 500,
                },
                {
                    "product_id": products["Azithral 500"],
                    "batch_no": "AZI-2601",
                    "expiry_date": "2027-09-30",
                    "mrp_paise": 4000,
                    "quantity_base": 30,
                    "free_qty_base": 0,
                    "purchase_rate_paise": 2800,
                    "gst_rate_basis_points": 1200,
                },
                {
                    "product_id": products["Morphine 10 mg"],
                    "batch_no": "MOR-2601",
                    "expiry_date": "2028-01-31",
                    "mrp_paise": 800,
                    "quantity_base": 20,
                    "free_qty_base": 0,
                    "purchase_rate_paise": 500,
                    "gst_rate_basis_points": 1200,
                },
            ],
        },
    )

    # Purchase invoice 2 from Sri Venkateswara Pharma Agencies.
    ensure_invoice(
        owner,
        {
            "supplier_id": suppliers["Sri Venkateswara Pharma Agencies"]["id"],
            "supplier_invoice_no": "SVP-4411",
            "invoice_date": "2026-12-05",
            "lines": [
                {
                    "product_id": products["ORS Powder"],
                    "batch_no": "ORS-2601",
                    "expiry_date": "2027-03-31",
                    "mrp_paise": 2500,
                    "quantity_base": 50,
                    "free_qty_base": 5,
                    "purchase_rate_paise": 1500,
                    "gst_rate_basis_points": 500,
                },
                {
                    "product_id": products["Surgical Gloves"],
                    "batch_no": "GLV-2601",
                    "expiry_date": "2029-06-30",
                    "mrp_paise": 1200,
                    "quantity_base": 20,
                    "free_qty_base": 0,
                    "purchase_rate_paise": 700,
                    "gst_rate_basis_points": 500,
                },
            ],
        },
    )

    # Purchase invoice 3 posted by the Inventory user.
    ensure_invoice(
        inventory,
        {
            "supplier_id": suppliers["Local Surgical Supplies"]["id"],
            "supplier_invoice_no": "LSS-0107",
            "invoice_date": "2026-12-10",
            "lines": [
                {
                    "product_id": products["Dolo 650"],
                    "batch_no": "DOL-2602",
                    "expiry_date": "2028-08-31",
                    "mrp_paise": 360,
                    "quantity_base": 40,
                    "free_qty_base": 0,
                    "purchase_rate_paise": 230,
                    "gst_rate_basis_points": 1200,
                },
                {
                    "product_id": products["Cetirizine 10"],
                    "batch_no": "CET-2602",
                    "expiry_date": "2027-12-31",
                    "mrp_paise": 250,
                    "quantity_base": 40,
                    "free_qty_base": 0,
                    "purchase_rate_paise": 150,
                    "gst_rate_basis_points": 500,
                },
            ],
        },
    )

    # Put every batch on a rack so shelf and rack views show data.
    for batch_no, rack in (
        ("DOL-2601", "A1"),
        ("AZI-2601", "A3"),
        ("MOR-2601", "A4"),
        ("CET-2601", "B2"),
        ("ORS-2601", "B3"),
        ("GLV-2601", "C1"),
        ("DOL-2602", "A1"),
        ("CET-2602", "B2"),
    ):
        batch_id = _batch_id(owner, batch_no)
        if owner.get(f"/stock/batches/{batch_id}")["rack"] != rack:
            owner.patch(f"/stock/batches/{batch_id}", {"rack": rack})

    # Purchase return (debit note) against invoice 1.
    existing_returns = owner.get("/purchases/returns")
    if not any(item["invoice_id"] == purchase1["id"] for item in existing_returns):
        azithral_line = next(
            line for line in purchase1["lines"] if line["product_name"] == "Azithral 500"
        )
        owner.post(
            "/purchases/returns",
            {
                "invoice_id": purchase1["id"],
                "return_date": "2026-12-12",
                "reason": "Near expiry stock received",
                "lines": [{"invoice_line_id": azithral_line["id"], "quantity_base": 2}],
            },
        )

    # Supplier payments.
    paid_refs = {
        payment["reference"]
        for row in suppliers.values()
        for payment in owner.get(f"/suppliers/{row['id']}/payments")
    }

    def pay(supplier_id: str, body: dict[str, Any]) -> None:
        if body.get("reference") in paid_refs:
            return
        owner.post(f"/suppliers/{supplier_id}/payments", body)

    pay(
        suppliers["MedPlus Distributors"]["id"],
        {
            "amount_paise": 50000,
            "paid_on": "2026-12-08",
            "mode": "bank",
            "reference": "NEFT-88231",
            "note": "Part payment against MP-2026-0912",
        },
    )
    pay(
        suppliers["MedPlus Distributors"]["id"],
        {
            "amount_paise": 10000,
            "paid_on": "2026-12-15",
            "mode": "upi",
            "reference": "UPI-SUP-001",
            "note": "Second part payment",
        },
    )
    pay(
        suppliers["Sri Venkateswara Pharma Agencies"]["id"],
        {
            "amount_paise": 25000,
            "paid_on": "2026-12-18",
            "mode": "cheque",
            "reference": "CHQ-445566",
            "note": "Advance against stock",
        },
    )

    # Stock adjustments.
    existing_reasons = {
        row["reason"]
        for product_name in ("Dolo 650", "Cetirizine 10")
        for row in owner.get("/stock/ledger", params={"product_id": products[product_name]})
    }
    if "Broken tablets during handling" not in existing_reasons:
        owner.post(
            "/stock/adjustments",
            {
                "batch_id": _batch_id(owner, "DOL-2601"),
                "quantity_delta": -5,
                "reason": "Broken tablets during handling",
                "reason_code": "damage",
            },
        )
    if "Extra strips found on shelf" not in existing_reasons:
        owner.post(
            "/stock/adjustments",
            {
                "batch_id": _batch_id(owner, "CET-2601"),
                "quantity_delta": 3,
                "reason": "Extra strips found on shelf",
                "reason_code": "count_correction",
            },
        )

    # Keep one batch quarantined, and show one quarantine with a release.
    damaged_id = _batch_id(owner, "GLV-DMG")
    if not owner.get(f"/stock/batches/{damaged_id}")["is_quarantined"]:
        owner.post(
            f"/stock/batches/{damaged_id}/quarantine",
            {"reason": "Water damaged packs"},
            ok=200,
        )
    ors_id = _batch_id(owner, "ORS-2601")
    audit = owner.get("/audit", params={"limit": 200})
    released = any(
        entry["action"] == "batch.released" and entry["entity_id"] == ors_id for entry in audit
    )
    if not released:
        if not owner.get(f"/stock/batches/{ors_id}")["is_quarantined"]:
            owner.post(
                f"/stock/batches/{ors_id}/quarantine",
                {"reason": "Suspected moisture"},
                ok=200,
            )
        owner.post(
            f"/stock/batches/{ors_id}/release",
            {"note": "Pack checked and found dry"},
            ok=200,
        )
    print("[OK] Stock, purchases, returns, payments and adjustments done")
    return {"purchase1": purchase1}


def _seed_sales(owner: Api, products: dict[str, str], apis: dict[str, Api]) -> dict[str, Any]:
    pharmacist = apis[PHARMACIST[0]]
    cashier = apis[CASHIER[0]]

    def sell(
        api: Api,
        key: str,
        day: str,
        lines: list[dict[str, Any]],
        payments: list[dict[str, Any]],
        **extra: Any,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "request_key": key,
            "sale_date": day,
            "lines": lines,
            "payments": payments,
            **extra,
        }
        return api.post("/sales/invoices", body)

    # S1: walk-in cash sale.
    s1 = sell(
        owner,
        "sample-sale-01",
        "2026-12-19",
        [
            {
                "product_id": products["Dolo 650"],
                "quantity_base": 10,
                "unit_price_paise": 350,
                "discount_paise": 0,
            }
        ],
        [{"mode": "cash", "amount_paise": 3500}],
        customer_name="Ramesh Kumar",
        customer_phone="9848012345",
        customer_state="Telangana",
        prescriber_name="Dr. P. Kumar",
        prescriber_reg_no="TS-22110",
    )
    # S2: split payment (UPI + card) with line discount.
    s2 = sell(
        owner,
        "sample-sale-02",
        "2026-12-20",
        [
            {
                "product_id": products["Cetirizine 10"],
                "quantity_base": 10,
                "unit_price_paise": 250,
                "discount_paise": 100,
            }
        ],
        [
            {"mode": "upi", "amount_paise": 1500, "reference": "UPI-20261220-001"},
            {"mode": "card", "amount_paise": 900, "reference": "CARD-20261220-001"},
        ],
        customer_name="Lakshmi",
        customer_phone="9700123456",
        customer_state="Telangana",
    )

    # Customers for credit sales.
    def ensure_customer(name: str, phone: str, limit: int) -> dict[str, Any]:
        for row in owner.get("/customers"):
            if row["phone"] == phone:
                return row
        return owner.post("/customers", {"name": name, "phone": phone, "credit_limit_paise": limit})

    ravi = ensure_customer("Ravi Kumar", "9876543210", 500000)
    meena = ensure_customer("Meena Devi", "9876500001", 300000)

    # S3: part-cash, part-credit sale billed by the Cashier.
    sell(
        cashier,
        "sample-sale-03",
        "2026-12-21",
        [
            {
                "product_id": products["Dolo 650"],
                "quantity_base": 15,
                "unit_price_paise": 350,
                "discount_paise": 250,
            }
        ],
        [{"mode": "cash", "amount_paise": 1000}],
        customer_id=ravi["id"],
        prescriber_name="Dr. P. Kumar",
        prescriber_reg_no="TS-22110",
        supervisor_username=PHARMACIST[0],
        supervisor_password=SAMPLE_PASSWORD,
    )
    # S4: full credit sale.
    s4 = sell(
        owner,
        "sample-sale-04",
        "2026-12-18",
        [
            {
                "product_id": products["ORS Powder"],
                "quantity_base": 4,
                "unit_price_paise": 2500,
                "discount_paise": 0,
            }
        ],
        [],
        customer_id=meena["id"],
    )
    # S5: inter-state sale (Karnataka) so IGST shows on reports.
    sell(
        owner,
        "sample-sale-05",
        "2026-12-21",
        [
            {
                "product_id": products["Dolo 650"],
                "quantity_base": 10,
                "unit_price_paise": 350,
                "discount_paise": 0,
            }
        ],
        [{"mode": "card", "amount_paise": 3500, "reference": "CARD-8891"}],
        customer_name="Suresh",
        customer_phone="9440123456",
        customer_state="Karnataka",
        prescriber_name="Dr. M. Iyer",
        prescriber_reg_no="KA-45678",
        prescription_ref="RX-2026-117",
    )
    # S6: Schedule H1 sale by the Pharmacist.
    sell(
        pharmacist,
        "sample-sale-06",
        "2026-12-22",
        [
            {
                "product_id": products["Azithral 500"],
                "quantity_base": 3,
                "unit_price_paise": 4000,
                "discount_paise": 0,
            }
        ],
        [{"mode": "cash", "amount_paise": 12000}],
        customer_name="Asha Rani",
        customer_phone="9012345678",
        customer_state="Telangana",
        prescriber_name="Dr. S. Rao",
        prescriber_reg_no="TS-54321",
        prescription_ref="RX-2026-118",
    )
    # S7: Schedule H1 sale by the Cashier with Pharmacist supervision.
    sell(
        cashier,
        "sample-sale-07",
        "2026-12-22",
        [
            {
                "product_id": products["Azithral 500"],
                "quantity_base": 2,
                "unit_price_paise": 4000,
                "discount_paise": 0,
            }
        ],
        [{"mode": "upi", "amount_paise": 8000, "reference": "UPI-H1-002"}],
        customer_name="Mohan Das",
        customer_phone="9012345679",
        customer_state="Telangana",
        prescriber_name="Dr. K. Verma",
        prescriber_reg_no="TS-99887",
        prescription_ref="RX-2026-119",
        supervisor_username=PHARMACIST[0],
        supervisor_password=SAMPLE_PASSWORD,
    )
    # S8: Schedule X sale with prescription details.
    sell(
        owner,
        "sample-sale-08",
        "2026-12-22",
        [
            {
                "product_id": products["Morphine 10 mg"],
                "quantity_base": 2,
                "unit_price_paise": 800,
                "discount_paise": 0,
            }
        ],
        [{"mode": "cash", "amount_paise": 1600}],
        customer_name="Rahul Nair",
        customer_phone="9812345670",
        customer_state="Telangana",
        prescriber_name="Dr. A. Sharma",
        prescriber_reg_no="TS-11223",
        prescription_ref="RX-X-2026-01",
    )
    # S9: sale with an explicit later batch and a reason.
    sell(
        owner,
        "sample-sale-09",
        "2026-12-22",
        [
            {
                "product_id": products["Dolo 650"],
                "batch_id": _batch_id(owner, "DOL-2602"),
                "quantity_base": 10,
                "unit_price_paise": 350,
                "discount_paise": 0,
                "batch_override_reason": "Customer asked for longer expiry",
            }
        ],
        [{"mode": "cash", "amount_paise": 3500}],
        customer_name="Walk-in customer",
        prescriber_name="Dr. P. Kumar",
        prescriber_reg_no="TS-22110",
    )
    # One bill left on hold so the held-bills screen shows data.
    owner.post(
        "/sales/held-bills",
        {
            "request_key": "sample-held-01",
            "sale_date": "2026-12-23",
            "lines": [
                {
                    "product_id": products["Dolo 650"],
                    "quantity_base": 3,
                    "unit_price_paise": 350,
                    "discount_paise": 0,
                }
            ],
            "customer_name": "Vijay (held bill)",
            "customer_phone": "9988776655",
        },
    )

    # Sale returns: cash with restock, UPI without restock, and credit.
    owner.post(
        "/sales/returns",
        {
            "request_key": "sample-return-01",
            "invoice_id": s1["id"],
            "return_date": "2026-12-20",
            "reason": "Customer returned extra tablets",
            "refund_mode": "cash",
            "lines": [
                {"invoice_line_id": s1["lines"][0]["id"], "quantity_base": 5, "restock": True}
            ],
        },
    )
    owner.post(
        "/sales/returns",
        {
            "request_key": "sample-return-02",
            "invoice_id": s2["id"],
            "return_date": "2026-12-21",
            "reason": "Damaged tablets",
            "refund_mode": "upi",
            "refund_reference": "UPI-REF-20261221",
            "lines": [
                {"invoice_line_id": s2["lines"][0]["id"], "quantity_base": 2, "restock": False}
            ],
        },
    )
    owner.post(
        "/sales/returns",
        {
            "request_key": "sample-return-03",
            "invoice_id": s4["id"],
            "return_date": "2026-12-19",
            "reason": "Seal broken at delivery",
            "refund_mode": "credit",
            "lines": [
                {"invoice_line_id": s4["lines"][0]["id"], "quantity_base": 1, "restock": True}
            ],
        },
    )

    # Customer collections against credit dues.
    def collect(customer_id: str, body: dict[str, Any]) -> None:
        existing_payments = owner.get(f"/customers/{customer_id}/payments")
        if any(item["note"] == body["note"] for item in existing_payments):
            return
        owner.post(f"/customers/{customer_id}/payments", body)

    collect(
        ravi["id"],
        {
            "amount_paise": 1500,
            "received_on": "2026-12-22",
            "mode": "upi",
            "reference": "UPI-COL-001",
            "note": "Part payment against credit bill",
        },
    )
    collect(
        meena["id"],
        {
            "amount_paise": 2000,
            "received_on": "2026-12-22",
            "mode": "cash",
            "reference": None,
            "note": "Advance against dues",
        },
    )
    print("[OK] Sales, returns and customer credit done")
    return {"ravi": ravi, "meena": meena}


def _seed_stock_count(owner: Api, apis: dict[str, Api]) -> None:
    inventory = apis[INVENTORY[0]]
    manager = apis[MANAGER[0]]
    note = "Monthly stock count for shelf A1"
    if any(item["note"] == note for item in owner.get("/stock/counts")):
        print("[SKIP] Stock count already exists")
        return
    count = inventory.post("/stock/counts", {"rack": "A1", "note": note})
    lines = count["lines"]
    if not lines:
        print("[SKIP] Stock count has no open lines")
        return
    entries = []
    for index, line in enumerate(lines):
        counted = line["system_qty_base"] - 2 if index == 0 else line["system_qty_base"]
        entries.append({"line_id": line["id"], "counted_qty_base": max(counted, 0)})
    inventory.put(f"/stock/counts/{count['id']}/counts", {"lines": entries})
    inventory.post(f"/stock/counts/{count['id']}/review", ok=200)
    manager.post(f"/stock/counts/{count['id']}/reconcile", ok=200)
    print("[OK] Stock count created, reviewed and reconciled")


def _seed_cash_shifts(apis: dict[str, Api]) -> None:
    owner = apis["owner"]
    cashier = apis[CASHIER[0]]
    closing_note = "Short by 50 paise, counter checked"
    shifts = owner.get("/cash-shifts")
    if not any(item["closing_note"] == closing_note for item in shifts):
        open_shifts = [item for item in shifts if item["status"] == "open"]
        if open_shifts:
            shift_id = open_shifts[0]["id"]
            cashier.post(
                f"/cash-shifts/{shift_id}/movements",
                {
                    "movement_type": "expense",
                    "amount_paise": 1500,
                    "reason": "Cleaning supplies",
                    "reference": "BILL-221",
                },
            )
            cashier.post(
                f"/cash-shifts/{shift_id}/movements",
                {
                    "movement_type": "withdrawal",
                    "amount_paise": 5000,
                    "reason": "Owner cash withdrawal",
                    "reference": "SELF-01",
                },
            )
            cashier.post(
                f"/cash-shifts/{shift_id}/close",
                {
                    "counted_cash_paise": 13300,
                    "closing_note": closing_note,
                },
                ok=200,
            )
    # Leave a fresh open shift for billing at the counter.
    if not any(item["status"] == "open" for item in owner.get("/cash-shifts")):
        cashier.post("/cash-shifts", {"counter_name": "Main", "opening_float_paise": 200000})
    print("[OK] Cash shifts and movements done")


def _print_summary(client: TestClient, token: str) -> None:
    import base64

    from sqlcipher3 import dbapi2 as sqlcipher_dbapi

    from app.config import get_settings
    from app.db.keys import FILE_HEADER, unprotect_key

    settings = get_settings()
    lines = settings.key_path.read_text(encoding="ascii").splitlines()
    if lines[0].strip() != FILE_HEADER:
        raise SystemExit("Database key file is not valid.")
    key_hex = unprotect_key(base64.b64decode(lines[1].strip())).hex()
    conn = sqlcipher_dbapi.connect(str(settings.database_path))
    try:
        conn.execute(f"PRAGMA key = \"x'{key_hex}'\"")
        conn.execute("PRAGMA query_only = ON")
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        print("Table row counts:")
        for table in tables:
            count = conn.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
            print(f"  {count:4d}  {table}")
    finally:
        conn.close()

    verify = client.get("/audit/verify", headers={"Authorization": f"Bearer {token}"}).json()
    print(f"Audit chain valid: {verify['valid']} ({verify['entries']} entries)")


def main() -> None:
    settings = Settings(jobs_enabled=False)
    app = create_app(settings)
    created_usernames = {MANAGER[0], PHARMACIST[0], CASHIER[0], INVENTORY[0]}
    with TestClient(app) as client:
        token, temp_session_id = _create_owner_session(app.state.engine)
        owner = Api(client, token)
        apis: dict[str, Api] = {"owner": owner}

        if owner.get("/catalogue/products"):
            print("[INFO] Products exist. Adding only the sample records that are missing.")
        _seed_settings(owner)
        products = _seed_catalogue(owner)
        apis.update(_seed_users(owner, client))
        suppliers = _seed_suppliers(owner)
        _seed_stock(owner, products, suppliers, apis[INVENTORY[0]])
        _seed_sales(owner, products, apis)
        _seed_stock_count(owner, apis)
        _seed_cash_shifts(apis)
        owner.post("/backups", {"passphrase": "Medistore@2026"})
        print("[OK] Manual backup created with passphrase Medistore@2026")

        for username, api in apis.items():
            if username in created_usernames:
                api.client.post("/auth/logout", headers=api.headers)
        _print_summary(client, token)
        _remove_owner_session(app.state.engine, temp_session_id)
    print(f"Sample staff passwords: {SAMPLE_PASSWORD} (users: priya, arjun, neha, vikram)")


def _remove_owner_session(engine: Any, session_id: Any) -> None:
    with Session(engine) as db:
        row = db.get(UserSession, session_id)
        if row is not None:
            db.delete(row)
            db.commit()


if __name__ == "__main__":
    main()
