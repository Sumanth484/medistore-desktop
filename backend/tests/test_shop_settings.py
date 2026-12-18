import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_SETTINGS_UPDATED,
    Actor,
    list_audit_entries,
    verify_audit_chain,
)
from app.db.models import Setting
from app.domain.auth import create_first_owner
from app.domain.errors import InvalidInputError
from app.domain.shop_settings import (
    SettingGroup,
    get_all_settings,
    get_setting_group,
    update_setting_group,
)
from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner

PASSWORD = "strong-pass-1"
VALID_GSTIN = "29ABCDE1234F1Z5"
CASHIER_PASS = "cashier-pass-1"


def test_defaults_before_first_save(db_session: Session) -> None:
    settings = get_all_settings(db_session)
    assert set(settings) == set(SettingGroup)
    profile = get_setting_group(db_session, SettingGroup.SHOP_PROFILE)
    assert profile.shop_name == ""
    layout = get_setting_group(db_session, SettingGroup.INVOICE_LAYOUT)
    assert layout.paper_size == "80mm"
    assert layout.copies == 1
    assert layout.show_gstin is True
    assert get_setting_group(db_session, SettingGroup.BACKUP_TARGETS).local_folder == ""


def test_update_persists_and_audits(db_session: Session) -> None:
    owner = create_first_owner(db_session, "owner", "Shop Owner", PASSWORD)
    actor = Actor(user_id=owner.id, username=owner.username)
    update_setting_group(
        db_session,
        SettingGroup.SHOP_PROFILE,
        {
            "shop_name": "Sri Meds",
            "address_line1": "12 Main Road",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "500001",
            "phone": "04012345678",
            "email": "shop@example.com",
        },
        actor=actor,
    )
    gst = update_setting_group(
        db_session, SettingGroup.GST, {"gstin": VALID_GSTIN.lower()}, actor=actor
    )
    licences = update_setting_group(
        db_session,
        SettingGroup.DRUG_LICENCES,
        {
            "retail_licence_number": "20B/123",
            "retail_valid_until": "2027-03-31",
            "wholesale_licence_number": "21B/456",
        },
        actor=actor,
    )
    layout = update_setting_group(
        db_session,
        SettingGroup.INVOICE_LAYOUT,
        {"paper_size": "A4", "copies": 2, "footer_note": "Thank you"},
        actor=actor,
    )
    update_setting_group(
        db_session,
        SettingGroup.PRINTERS,
        {"invoice_printer": "Thermal-80mm", "report_printer": "Office-A4"},
        actor=actor,
    )
    update_setting_group(
        db_session,
        SettingGroup.BACKUP_TARGETS,
        {"local_folder": r"D:\Medistore\backups", "usb_folder": r"E:\backup"},
        actor=actor,
    )
    assert gst.gstin == VALID_GSTIN
    assert licences.retail_valid_until == date(2027, 3, 31)
    assert layout.paper_size == "A4"

    profile = get_setting_group(db_session, SettingGroup.SHOP_PROFILE)
    assert profile.shop_name == "Sri Meds"
    assert profile.city == "Hyderabad"
    row = db_session.get(Setting, SettingGroup.SHOP_PROFILE.value)
    assert row is not None
    assert row.updated_by == owner.id
    assert json.loads(row.value)["shop_name"] == "Sri Meds"
    printers = get_setting_group(db_session, SettingGroup.PRINTERS)
    assert printers.invoice_printer == "Thermal-80mm"
    backup = get_setting_group(db_session, SettingGroup.BACKUP_TARGETS)
    assert backup.usb_folder == r"E:\backup"

    entries = list_audit_entries(db_session, limit=50)
    setting_entries = [entry for entry in entries if entry.action == ACTION_SETTINGS_UPDATED]
    assert len(setting_entries) == 6
    profile_entry = next(entry for entry in setting_entries if entry.entity_id == "shop_profile")
    assert profile_entry.username == "owner"
    assert profile_entry.detail is not None
    detail = json.loads(profile_entry.detail)
    assert detail["group"] == "shop_profile"
    assert "shop_name" in detail["changed_fields"]
    assert "Sri Meds" not in profile_entry.detail
    all_text = json.dumps([(entry.summary, entry.detail) for entry in entries])
    assert VALID_GSTIN not in all_text
    assert "shop@example.com" not in all_text
    assert verify_audit_chain(db_session).valid is True

    updated_profile = profile.model_dump(mode="json")
    updated_profile["city"] = "Warangal"
    update_setting_group(db_session, SettingGroup.SHOP_PROFILE, updated_profile, actor=actor)
    newest = list_audit_entries(db_session, limit=1)[0]
    assert newest.detail is not None
    assert json.loads(newest.detail)["changed_fields"] == ["city"]


def test_validation_errors_leave_no_rows_or_audit(db_session: Session) -> None:
    with pytest.raises(InvalidInputError):
        update_setting_group(db_session, SettingGroup.GST, {"gstin": "12345"})
    with pytest.raises(InvalidInputError):
        update_setting_group(db_session, SettingGroup.SHOP_PROFILE, {"pincode": "123"})
    with pytest.raises(InvalidInputError):
        update_setting_group(db_session, SettingGroup.SHOP_PROFILE, {"email": "not-an-email"})
    with pytest.raises(InvalidInputError):
        update_setting_group(db_session, SettingGroup.SHOP_PROFILE, {"unknown_field": "x"})
    with pytest.raises(InvalidInputError):
        update_setting_group(db_session, SettingGroup.INVOICE_LAYOUT, {"paper_size": "A3"})
    with pytest.raises(InvalidInputError):
        update_setting_group(db_session, SettingGroup.INVOICE_LAYOUT, {"copies": 5})
    assert db_session.get(Setting, SettingGroup.GST.value) is None
    assert list_audit_entries(db_session) == []


def test_settings_api_permissions_and_persistence(client: TestClient) -> None:
    setup_owner(client)
    owner_token = login_json(client, "owner", OWNER_PASS)["token"]
    created = client.post(
        "/users",
        json={
            "username": "cashier",
            "full_name": "Counter Cashier",
            "password": CASHIER_PASS,
            "role": "Cashier",
        },
        headers=auth_headers(owner_token),
    )
    assert created.status_code == 201
    cashier_token = login_json(client, "cashier", CASHIER_PASS)["token"]

    assert client.get("/settings").status_code == 401
    read = client.get("/settings", headers=auth_headers(cashier_token))
    assert read.status_code == 200
    body = read.json()
    assert set(body) == {group.value for group in SettingGroup}
    assert body["shop_profile"]["shop_name"] == ""
    assert body["invoice_layout"]["paper_size"] == "80mm"

    denied = client.put(
        "/settings/shop_profile",
        json={"shop_name": "Not Allowed"},
        headers=auth_headers(cashier_token),
    )
    assert denied.status_code == 403

    saved_profile = client.put(
        "/settings/shop_profile",
        json={
            "shop_name": "Sri Meds",
            "address_line1": "12 Main Road",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "500001",
            "phone": "04012345678",
        },
        headers=auth_headers(owner_token),
    )
    assert saved_profile.status_code == 200
    assert saved_profile.json()["shop_name"] == "Sri Meds"

    saved_gst = client.put(
        "/settings/gst",
        json={"gstin": VALID_GSTIN.lower()},
        headers=auth_headers(owner_token),
    )
    assert saved_gst.status_code == 200
    assert saved_gst.json()["gstin"] == VALID_GSTIN

    saved_licences = client.put(
        "/settings/drug_licences",
        json={
            "retail_licence_number": "20B/123",
            "retail_valid_until": "2027-03-31",
        },
        headers=auth_headers(owner_token),
    )
    assert saved_licences.status_code == 200
    assert saved_licences.json()["retail_valid_until"] == "2027-03-31"
    assert saved_licences.json()["wholesale_licence_number"] == ""

    layout = client.put(
        "/settings/invoice_layout",
        json={"paper_size": "A5", "copies": 2, "footer_note": "Get well soon"},
        headers=auth_headers(owner_token),
    )
    assert layout.status_code == 200
    printers = client.put(
        "/settings/printers",
        json={"invoice_printer": "Thermal-80mm"},
        headers=auth_headers(owner_token),
    )
    assert printers.status_code == 200
    backup = client.put(
        "/settings/backup_targets",
        json={"local_folder": r"D:\Medistore\backups", "usb_folder": r"E:\backup"},
        headers=auth_headers(owner_token),
    )
    assert backup.status_code == 200

    reread = client.get("/settings", headers=auth_headers(cashier_token))
    assert reread.status_code == 200
    full = reread.json()
    assert full["shop_profile"]["city"] == "Hyderabad"
    assert full["gst"]["gstin"] == VALID_GSTIN
    assert full["drug_licences"]["retail_licence_number"] == "20B/123"
    assert full["invoice_layout"]["paper_size"] == "A5"
    assert full["printers"]["invoice_printer"] == "Thermal-80mm"
    assert full["backup_targets"]["usb_folder"] == r"E:\backup"

    group_read = client.get("/settings/gst", headers=auth_headers(cashier_token))
    assert group_read.status_code == 200
    assert group_read.json() == {"gstin": VALID_GSTIN}

    bad_gst = client.put("/settings/gst", json={"gstin": "bad"}, headers=auth_headers(owner_token))
    assert bad_gst.status_code == 422
    unknown_group = client.put(
        "/settings/unknown_group", json={}, headers=auth_headers(owner_token)
    )
    assert unknown_group.status_code == 422

    verify = client.get("/audit/verify", headers=auth_headers(owner_token))
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    audit_entries = client.get(
        "/audit", params={"limit": 50}, headers=auth_headers(owner_token)
    ).json()
    assert sum(1 for entry in audit_entries if entry["action"] == ACTION_SETTINGS_UPDATED) == 6
    assert all(VALID_GSTIN not in json.dumps(entry) for entry in audit_entries)
