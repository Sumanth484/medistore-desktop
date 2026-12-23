"""Request and response bodies for auth, user and role endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.domain.shop_settings import (
    BackupTargetsSettings,
    DrugLicenceSettings,
    GstSettings,
    InvoiceLayoutSettings,
    PrinterSettings,
    ShopProfileSettings,
)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


class UnlockRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class OwnerSetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    full_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=200)


class UserInfo(BaseModel):
    id: uuid.UUID
    username: str
    full_name: str
    role: str
    permissions: list[str]
    must_change_password: bool


class LoginResponse(BaseModel):
    token: str
    expires_at: datetime
    user: UserInfo


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    full_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=200)
    role: str = Field(default="Cashier", min_length=1, max_length=50)
    must_change_password: bool = True


class UserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=100)
    role: str | None = Field(default=None, min_length=1, max_length=50)
    is_active: bool | None = None


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=200)


class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    full_name: str
    role: str
    is_active: bool
    must_change_password: bool
    failed_login_count: int
    locked_until: datetime | None
    last_login_at: datetime | None
    created_at: datetime


class RoleOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    is_system: bool
    permissions: list[str]


class RolePermissionsUpdateRequest(BaseModel):
    permissions: list[str]


class AuditEntryOut(BaseModel):
    seq: int
    id: uuid.UUID
    created_at: datetime
    user_id: uuid.UUID | None
    username: str | None
    action: str
    entity_type: str | None
    entity_id: str | None
    summary: str
    detail: str | None
    prev_hash: str
    entry_hash: str


class AuditVerifyResponse(BaseModel):
    valid: bool
    entries: int
    broken_at_seq: int | None
    head_hash: str


class SettingsResponse(BaseModel):
    shop_profile: ShopProfileSettings
    gst: GstSettings
    drug_licences: DrugLicenceSettings
    invoice_layout: InvoiceLayoutSettings
    printers: PrinterSettings
    backup_targets: BackupTargetsSettings
