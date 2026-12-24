"""Request and response models for backup, licence, update and system endpoints."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class BackupOut(BaseModel):
    file_name: str
    created_at: datetime
    size_bytes: int
    app_version: str
    schema_revision: str
    label: str
    sha256: str
    last_audit_hash: str
    last_audit_seq: int
    last_sale_invoice_no: str | None
    stock_value_paise: int
    copied_to: list[str]


class BackupCreateRequest(BaseModel):
    passphrase: str | None = Field(default=None, min_length=1, max_length=200)


class BackupPassphraseOut(BaseModel):
    passphrase: str


class BackupVerifyRequest(BaseModel):
    passphrase: str = Field(min_length=1, max_length=200)
    file_name: str | None = Field(default=None, max_length=120)
    path: str | None = Field(default=None, max_length=500)


class BackupVerifyOut(BaseModel):
    file_name: str
    schema_revision: str


class BackupRestoreRequest(BaseModel):
    passphrase: str = Field(min_length=1, max_length=200)
    file_name: str | None = Field(default=None, max_length=120)
    path: str | None = Field(default=None, max_length=500)


class BackupRestoreOut(BaseModel):
    file_name: str
    schema_revision: str
    safety_copy: str
    message: str


class LicenceActivateRequest(BaseModel):
    licence_key: str = Field(min_length=8, max_length=4000)


class LicenceBootstrapOut(BaseModel):
    state: str
    read_only: bool
    message: str
    device_id: str | None
    fingerprint_hint: str
    trial_ends_at: datetime | None


class LicenceStatusOut(BaseModel):
    state: str
    read_only: bool
    message: str
    licence_id: str | None
    expires_at: datetime | None
    trial_ends_at: datetime | None
    last_validation_at: datetime | None


class LicenceOut(BaseModel):
    status: str
    activated: bool
    message: str
    licence_id: str | None
    licensee: str | None
    issued_at: date | None
    expires_at: date | None
    days_left: int | None
    features: list[str]
    machine_code: str
    trial_ends_at: date | None
    trial_days_left: int | None


class UpdateVerifyRequest(BaseModel):
    package: str = Field(min_length=1, max_length=8000)


class UpdateOut(BaseModel):
    version: str
    released_at: str
    notes: str
    sha256: str
    url: str
    current_version: str
    is_newer: bool


class IntegrityOut(BaseModel):
    ok: bool
    database_ok: bool
    stock_ok: bool
    mismatched_batches: list[str]
    audit_ok: bool
    audit_entries: int
    audit_head_hash: str
    checked_at: datetime


class DiagnosticsOut(BaseModel):
    app_version: str
    schema_revision: str
    database_size_bytes: int
    integrity: IntegrityOut
    counts: dict[str, int]
    licence: LicenceStatusOut
    latest_backup: BackupOut | None
    backup_count: int


class JobRunRequest(BaseModel):
    run_backup: bool = True


class JobRunOut(BaseModel):
    ran_at: str
    integrity_ok: bool
    sessions_revoked: int
    backup: str | None
