from datetime import date, timedelta
from pathlib import Path
from typing import Any, cast

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.common.signing import encode_signed_json
from app.config import Settings
from app.db.models import Batch
from app.main import create_app
from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner


def _keypair() -> tuple[str, str]:
    private = Ed25519PrivateKey.generate()
    private_hex = private.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    ).hex()
    public_hex = (
        private.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )
    return private_hex, public_hex


def _licence(private_hex: str, *, expires_delta: int = 365, machine_code: str | None = None) -> str:
    today = date.today()
    payload: dict[str, object] = {
        "version": 1,
        "licence_id": "LIC-1001",
        "licensee": "Test Pharmacy",
        "issued_at": today.isoformat(),
        "expires_at": (today + timedelta(days=expires_delta)).isoformat(),
        "features": ["reports"],
    }
    if machine_code is not None:
        payload["machine_code"] = machine_code
    return encode_signed_json(payload, private_hex, "MDS1")


def _update_token(private_hex: str, version: str = "9.9.9") -> str:
    return encode_signed_json(
        {
            "version": version,
            "released_at": "2026-12-20",
            "notes": "Faster billing.",
            "sha256": "",
            "url": "",
        },
        private_hex,
        "MDU1",
    )


def test_system_endpoints(tmp_path: Path) -> None:
    private_hex, public_hex = _keypair()
    settings = Settings(
        data_dir=tmp_path / "data",
        jobs_enabled=False,
        licence_public_key_hex=public_hex,
        update_public_key_hex=public_hex,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        setup_owner(client)
        owner = auth_headers(str(login_json(client, "owner", OWNER_PASS)["token"]))
        created = client.post(
            "/users",
            json={
                "username": "manager",
                "full_name": "Manager",
                "password": "manager-pass-1",
                "role": "Manager",
            },
            headers=owner,
        )
        assert created.status_code == 201, created.text
        manager = auth_headers(str(login_json(client, "manager", "manager-pass-1")["token"]))

        trial = client.get("/licence", headers=owner)
        assert trial.status_code == 200, trial.text
        trial_body = trial.json()
        assert trial_body["status"] == "trial"
        assert trial_body["activated"] is True
        assert trial_body["trial_days_left"] == 30
        assert trial_body["machine_code"]
        assert client.get("/licence", headers=manager).status_code == 200
        assert client.get("/licence").status_code == 401

        expired = client.post(
            "/licence/activate",
            json={"licence_key": _licence(private_hex, expires_delta=-1)},
            headers=owner,
        )
        assert expired.status_code == 422
        wrong_machine = client.post(
            "/licence/activate",
            json={"licence_key": _licence(private_hex, machine_code="AAAA-BBBB-CCCC-DDDD")},
            headers=owner,
        )
        assert wrong_machine.status_code == 422
        tampered = client.post(
            "/licence/activate",
            json={"licence_key": _licence(private_hex)[:-4] + "AAAA"},
            headers=owner,
        )
        assert tampered.status_code == 422
        assert (
            client.post(
                "/licence/activate",
                json={"licence_key": _licence(private_hex)},
                headers=manager,
            ).status_code
            == 403
        )

        valid = client.post(
            "/licence/activate",
            json={"licence_key": _licence(private_hex)},
            headers=owner,
        )
        assert valid.status_code == 200, valid.text
        assert valid.json()["status"] == "active"
        assert valid.json()["licensee"] == "Test Pharmacy"
        assert valid.json()["days_left"] == 365
        active = client.get("/licence", headers=owner).json()
        assert active["status"] == "active"
        assert active["licence_id"] == "LIC-1001"

        update_response = client.post(
            "/updates/verify",
            json={"package": _update_token(private_hex)},
            headers=owner,
        )
        assert update_response.status_code == 200, update_response.text
        assert update_response.json()["is_newer"] is True
        assert update_response.json()["current_version"] == "0.1.0"
        old_update = client.post(
            "/updates/verify",
            json={"package": _update_token(private_hex, "0.0.1")},
            headers=owner,
        )
        assert old_update.status_code == 200
        assert old_update.json()["is_newer"] is False
        bad_update = client.post(
            "/updates/verify",
            json={"package": _update_token(private_hex)[:-4] + "AAAA"},
            headers=owner,
        )
        assert bad_update.status_code == 422
        assert (
            client.post(
                "/updates/verify",
                json={"package": _update_token(private_hex)},
                headers=manager,
            ).status_code
            == 403
        )

        integrity = client.get("/system/integrity", headers=owner)
        assert integrity.status_code == 200, integrity.text
        assert integrity.json()["ok"] is True
        assert client.get("/system/integrity", headers=manager).status_code == 403

        rate = client.post(
            "/catalogue/tax-rates",
            json={"name": "GST 12%", "rate_basis_points": 1200, "effective_from": "2020-01-01"},
            headers=owner,
        )
        assert rate.status_code == 201, rate.text
        product = client.post(
            "/catalogue/products",
            json={
                "name": "Thermometer",
                "product_type": "other",
                "base_unit": "piece",
                "hsn_code": "9025",
                "gst_rate_basis_points": 1200,
                "salts": [],
                "pack_units": [],
            },
            headers=owner,
        )
        assert product.status_code == 201, product.text
        batch = client.post(
            "/stock/batches",
            json={
                "product_id": product.json()["id"],
                "batch_no": "T-1",
                "expiry_date": "2027-06-30",
                "mrp_paise": 3000,
                "purchase_rate_paise": 1800,
                "opening_qty_base": 5,
                "rack": "R1",
            },
            headers=owner,
        )
        assert batch.status_code == 201, batch.text

        job = client.post("/jobs/run", json={"run_backup": True}, headers=owner)
        assert job.status_code == 200, job.text
        job_body = cast(dict[str, Any], job.json())
        assert job_body["integrity_ok"] is True
        assert job_body["backup"] and str(job_body["backup"]).endswith(".mdb")
        job_again = client.post("/jobs/run", json={"run_backup": False}, headers=owner)
        assert job_again.status_code == 200
        assert job_again.json()["backup"] is None
        assert client.post("/jobs/run", json={}, headers=manager).status_code == 403

        diagnostics = client.get("/system/diagnostics", headers=owner)
        assert diagnostics.status_code == 200, diagnostics.text
        diag = diagnostics.json()
        assert diag["app_version"] == "0.1.0"
        assert diag["schema_revision"] == "0012_inventory_control"
        assert diag["counts"]["products"] == 1
        assert diag["counts"]["batches"] == 1
        assert diag["backup_count"] == 1
        assert diag["latest_backup"]["schema_revision"] == "0012_inventory_control"
        assert diag["licence"]["status"] == "active"
        assert diag["integrity"]["ok"] is True
        assert client.get("/system/diagnostics", headers=manager).status_code == 403

        with Session(app.state.engine) as session:
            session.execute(update(Batch).values(qty_on_hand=99))
            session.commit()
        broken = client.get("/system/integrity", headers=owner).json()
        assert broken["ok"] is False
        assert broken["stock_ok"] is False
        assert broken["mismatched_batches"]

        entries = client.get("/audit", params={"limit": 200}, headers=owner).json()
        actions = {item["action"] for item in entries}
        assert {"licence.activated", "update.verified"} <= actions

        health = client.get("/health")
        assert health.status_code == 200
        assert health.headers["x-content-type-options"] == "nosniff"
        assert health.headers["x-frame-options"] == "DENY"
        assert health.headers["referrer-policy"] == "no-referrer"
        bad_host = client.get("/health", headers={"Host": "evil.example"})
        assert bad_host.status_code == 400
