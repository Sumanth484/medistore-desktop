from typing import Any, cast

from fastapi.testclient import TestClient

from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

MANAGER_PASS = "manager-pass-1"
BACKUP_PASS = "backup-pass-1"


def _seed(client: TestClient, headers: dict[str, str]) -> str:
    rate = client.post(
        "/catalogue/tax-rates",
        json={"name": "GST 12%", "rate_basis_points": 1200, "effective_from": "2020-01-01"},
        headers=headers,
    )
    assert rate.status_code in (201, 422), rate.text
    product = client.post(
        "/catalogue/products",
        json={
            "name": "Gloves Box",
            "product_type": "other",
            "base_unit": "box",
            "hsn_code": "4015",
            "gst_rate_basis_points": 1200,
            "salts": [],
            "pack_units": [],
        },
        headers=headers,
    )
    assert product.status_code == 201, product.text
    return str(product.json()["id"])


def _batch(
    client: TestClient, headers: dict[str, str], product_id: str, batch_no: str, qty: int
) -> Any:
    response = client.post(
        "/stock/batches",
        json={
            "product_id": product_id,
            "batch_no": batch_no,
            "expiry_date": "2027-06-30",
            "mrp_paise": 3000,
            "purchase_rate_paise": 1800,
            "opening_qty_base": qty,
            "rack": "R1",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_backup_restore_flow(client: TestClient) -> None:
    setup_owner(client)
    owner = auth_headers(str(login_json(client, "owner", OWNER_PASS)["token"]))
    client.post(
        "/users",
        json={
            "username": "manager",
            "full_name": "Manager",
            "password": MANAGER_PASS,
            "role": "Manager",
        },
        headers=owner,
    )
    manager = auth_headers(str(login_json(client, "manager", MANAGER_PASS)["token"]))
    product_id = _seed(client, owner)
    _batch(client, owner, product_id, "B-1", 10)

    assert client.get("/backups").status_code == 401
    assert client.get("/backups", headers=manager).status_code == 403
    assert (
        client.post("/backups", json={"passphrase": BACKUP_PASS}, headers=manager).status_code
        == 403
    )

    phrase = client.get("/backups/passphrase", headers=owner)
    assert phrase.status_code == 200
    assert len(phrase.json()["passphrase"]) >= 8

    short = client.post("/backups", json={"passphrase": "short"}, headers=owner)
    assert short.status_code == 422

    created = client.post("/backups", json={"passphrase": BACKUP_PASS}, headers=owner)
    assert created.status_code == 201, created.text
    backup = cast(dict[str, Any], created.json())
    assert backup["file_name"].endswith(".mdb")
    assert backup["schema_revision"] == "0014_subscription_licensing"
    assert backup["stock_value_paise"] == 18000
    assert backup["label"] == "manual"
    assert backup["copied_to"] == []
    file_name = backup["file_name"]

    listed = client.get("/backups", headers=owner)
    assert listed.status_code == 200
    assert [item["file_name"] for item in listed.json()] == [file_name]

    verified = client.post(
        "/backups/verify",
        json={"file_name": file_name, "passphrase": BACKUP_PASS},
        headers=owner,
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["schema_revision"] == "0014_subscription_licensing"
    wrong_verify = client.post(
        "/backups/verify",
        json={"file_name": file_name, "passphrase": "wrong-pass-1"},
        headers=owner,
    )
    assert wrong_verify.status_code == 422

    _batch(client, owner, product_id, "B-2", 5)
    names_before = {item["batch_no"] for item in client.get("/stock/batches", headers=owner).json()}
    assert names_before == {"B-1", "B-2"}

    wrong_restore = client.post(
        "/backups/restore",
        json={"file_name": file_name, "passphrase": "wrong-pass-1"},
        headers=owner,
    )
    assert wrong_restore.status_code == 422
    still_there = {item["batch_no"] for item in client.get("/stock/batches", headers=owner).json()}
    assert still_there == {"B-1", "B-2"}

    restored = client.post(
        "/backups/restore",
        json={"file_name": file_name, "passphrase": BACKUP_PASS},
        headers=owner,
    )
    assert restored.status_code == 200, restored.text
    body = restored.json()
    assert body["schema_revision"] == "0014_subscription_licensing"
    assert body["safety_copy"].startswith("safety-before-restore-")
    after = client.get("/stock/batches", headers=owner)
    assert after.status_code == 200
    names_after = {item["batch_no"] for item in after.json()}
    assert names_after == {"B-1"}

    verify = client.get("/audit/verify", headers=owner)
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    entries = client.get("/audit", params={"limit": 200}, headers=owner).json()
    actions = {item["action"] for item in entries}
    assert "backup.restored" in actions

    system_created = client.post("/backups", json={}, headers=owner)
    assert system_created.status_code == 201, system_created.text
    system_name = system_created.json()["file_name"]
    system_verify = client.post(
        "/backups/verify",
        json={"file_name": system_name, "passphrase": phrase.json()["passphrase"]},
        headers=owner,
    )
    assert system_verify.status_code == 200

    deleted = client.delete(f"/backups/{system_name}", headers=owner)
    assert deleted.status_code == 204
    names = [item["file_name"] for item in client.get("/backups", headers=owner).json()]
    assert system_name not in names
    assert client.delete(f"/backups/{system_name}", headers=owner).status_code == 404
    assert client.delete("/backups/not-a-backup.mdb", headers=owner).status_code == 422
    assert (
        client.post("/backups/restore", json={"passphrase": BACKUP_PASS}, headers=owner).status_code
        == 422
    )
