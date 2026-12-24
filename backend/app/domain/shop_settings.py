"""Shop settings stored in the setting table as validated JSON groups.

Groups: shop profile, GSTIN, drug licence numbers, invoice layout, printer
names and backup targets. Only the owner can change them; every group has
safe defaults for a fresh install.
"""

from __future__ import annotations

import re
from datetime import date
from enum import StrEnum
from typing import Any, Literal, overload

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy.orm import Session

from app.audit.service import ACTION_SETTINGS_UPDATED, Actor, append_audit_entry
from app.common.clock import utc_now
from app.db.models import Setting
from app.db.transaction import immediate_transaction
from app.domain.errors import InvalidInputError

_GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$")


class SettingGroup(StrEnum):
    SHOP_PROFILE = "shop_profile"
    GST = "gst"
    DRUG_LICENCES = "drug_licences"
    INVOICE_LAYOUT = "invoice_layout"
    PRINTERS = "printers"
    BACKUP_TARGETS = "backup_targets"


GROUP_LABELS: dict[SettingGroup, str] = {
    SettingGroup.SHOP_PROFILE: "Shop profile",
    SettingGroup.GST: "GST details",
    SettingGroup.DRUG_LICENCES: "Drug licence numbers",
    SettingGroup.INVOICE_LAYOUT: "Invoice layout",
    SettingGroup.PRINTERS: "Printer names",
    SettingGroup.BACKUP_TARGETS: "Backup targets",
}


class _SettingsModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ShopProfileSettings(_SettingsModel):
    shop_name: str = Field(default="", max_length=120)
    address_line1: str = Field(default="", max_length=150)
    address_line2: str = Field(default="", max_length=150)
    city: str = Field(default="", max_length=80)
    state: str = Field(default="", max_length=80)
    pincode: str = Field(default="", max_length=6)
    phone: str = Field(default="", max_length=20)
    email: str = Field(default="", max_length=120)

    @field_validator("pincode")
    @classmethod
    def _check_pincode(cls, value: str) -> str:
        if value and (len(value) != 6 or not value.isdigit()):
            raise ValueError("Pincode must be 6 digits.")
        return value

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        if value:
            local, _, domain = value.partition("@")
            if not local or "." not in domain:
                raise ValueError("Email address is not valid.")
        return value


class GstSettings(_SettingsModel):
    gstin: str = Field(default="", max_length=15)

    @field_validator("gstin")
    @classmethod
    def _check_gstin(cls, value: str) -> str:
        cleaned = value.upper()
        if cleaned and _GSTIN_PATTERN.fullmatch(cleaned) is None:
            raise ValueError("GSTIN must have 15 characters in the standard format.")
        return cleaned


class DrugLicenceSettings(_SettingsModel):
    retail_licence_number: str = Field(default="", max_length=40)
    retail_valid_until: date | None = None
    wholesale_licence_number: str = Field(default="", max_length=40)
    wholesale_valid_until: date | None = None


class InvoiceLayoutSettings(_SettingsModel):
    paper_size: Literal["80mm", "A4", "A5"] = "80mm"
    copies: int = Field(default=1, ge=1, le=3)
    header_note: str = Field(default="", max_length=200)
    footer_note: str = Field(default="", max_length=300)
    show_gstin: bool = True
    show_drug_licences: bool = True
    show_prescriber: bool = True
    show_batch_expiry: bool = True


class PrinterSettings(_SettingsModel):
    invoice_printer: str = Field(default="", max_length=120)
    report_printer: str = Field(default="", max_length=120)
    label_printer: str = Field(default="", max_length=120)
    paper_width_mm: int = Field(default=80, ge=58, le=112)
    chars_per_line: int = Field(default=48, ge=24, le=64)
    auto_print: bool = True
    copies: int = Field(default=1, ge=1, le=5)
    cutter_enabled: bool = False
    cut_mode: Literal["partial", "full"] = "partial"
    code_page: Literal["cp437", "cp850", "cp858", "cp1252"] = "cp437"
    feed_lines: int = Field(default=3, ge=0, le=10)


class BackupTargetsSettings(_SettingsModel):
    local_folder: str = Field(default="", max_length=260)
    usb_folder: str = Field(default="", max_length=260)
    cloud_folder: str = Field(default="", max_length=260)


SETTING_MODELS: dict[SettingGroup, type[_SettingsModel]] = {
    SettingGroup.SHOP_PROFILE: ShopProfileSettings,
    SettingGroup.GST: GstSettings,
    SettingGroup.DRUG_LICENCES: DrugLicenceSettings,
    SettingGroup.INVOICE_LAYOUT: InvoiceLayoutSettings,
    SettingGroup.PRINTERS: PrinterSettings,
    SettingGroup.BACKUP_TARGETS: BackupTargetsSettings,
}


@overload
def get_setting_group(
    session: Session, group: Literal[SettingGroup.SHOP_PROFILE]
) -> ShopProfileSettings: ...


@overload
def get_setting_group(session: Session, group: Literal[SettingGroup.GST]) -> GstSettings: ...


@overload
def get_setting_group(
    session: Session, group: Literal[SettingGroup.DRUG_LICENCES]
) -> DrugLicenceSettings: ...


@overload
def get_setting_group(
    session: Session, group: Literal[SettingGroup.INVOICE_LAYOUT]
) -> InvoiceLayoutSettings: ...


@overload
def get_setting_group(
    session: Session, group: Literal[SettingGroup.PRINTERS]
) -> PrinterSettings: ...


@overload
def get_setting_group(
    session: Session, group: Literal[SettingGroup.BACKUP_TARGETS]
) -> BackupTargetsSettings: ...


@overload
def get_setting_group(session: Session, group: SettingGroup) -> _SettingsModel: ...


def get_setting_group(session: Session, group: SettingGroup) -> _SettingsModel:
    """Return one settings group, or its defaults when it was never saved."""
    model = SETTING_MODELS[group]
    row = session.get(Setting, group.value)
    if row is None:
        return model()
    try:
        return model.model_validate_json(row.value)
    except ValidationError as exc:
        raise InvalidInputError(f"Stored settings for {group.value} are not valid.") from exc


def get_all_settings(session: Session) -> dict[SettingGroup, _SettingsModel]:
    return {group: get_setting_group(session, group) for group in SettingGroup}


@overload
def update_setting_group(
    session: Session,
    group: Literal[SettingGroup.SHOP_PROFILE],
    payload: dict[str, Any],
    actor: Actor | None = None,
) -> ShopProfileSettings: ...


@overload
def update_setting_group(
    session: Session,
    group: Literal[SettingGroup.GST],
    payload: dict[str, Any],
    actor: Actor | None = None,
) -> GstSettings: ...


@overload
def update_setting_group(
    session: Session,
    group: Literal[SettingGroup.DRUG_LICENCES],
    payload: dict[str, Any],
    actor: Actor | None = None,
) -> DrugLicenceSettings: ...


@overload
def update_setting_group(
    session: Session,
    group: Literal[SettingGroup.INVOICE_LAYOUT],
    payload: dict[str, Any],
    actor: Actor | None = None,
) -> InvoiceLayoutSettings: ...


@overload
def update_setting_group(
    session: Session,
    group: Literal[SettingGroup.PRINTERS],
    payload: dict[str, Any],
    actor: Actor | None = None,
) -> PrinterSettings: ...


@overload
def update_setting_group(
    session: Session,
    group: Literal[SettingGroup.BACKUP_TARGETS],
    payload: dict[str, Any],
    actor: Actor | None = None,
) -> BackupTargetsSettings: ...


@overload
def update_setting_group(
    session: Session,
    group: SettingGroup,
    payload: dict[str, Any],
    actor: Actor | None = None,
) -> _SettingsModel: ...


def update_setting_group(
    session: Session,
    group: SettingGroup,
    payload: dict[str, Any],
    actor: Actor | None = None,
) -> _SettingsModel:
    """Validate and save one settings group, and write an audit entry."""
    model = SETTING_MODELS[group]
    try:
        validated = model.model_validate(payload)
    except ValidationError as exc:
        first = exc.errors()[0]
        field = ".".join(str(part) for part in first["loc"]) or "value"
        raise InvalidInputError(f"Invalid {group.value} setting {field}: {first['msg']}") from exc
    with immediate_transaction(session):
        current = get_setting_group(session, group)
        changed = sorted(
            key for key in model.model_fields if getattr(current, key) != getattr(validated, key)
        )
        row = session.get(Setting, group.value)
        if row is None:
            row = Setting(key=group.value, value=validated.model_dump_json())
            session.add(row)
        else:
            row.value = validated.model_dump_json()
        row.updated_at = utc_now()
        row.updated_by = actor.user_id if actor is not None else None
        append_audit_entry(
            session,
            action=ACTION_SETTINGS_UPDATED,
            actor=actor,
            entity_type="setting",
            entity_id=group.value,
            summary=f"Updated {GROUP_LABELS[group].lower()} settings",
            detail={"group": group.value, "changed_fields": changed},
        )
    return validated
