"""Request models for the licensing API."""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

DEVICE_ID_PATTERN = re.compile(r"^[0-9a-fA-F-]{36}$")


def _canonical_device_id(value: str) -> str:
    if DEVICE_ID_PATTERN.fullmatch(value.strip()) is None:
        raise ValueError("device_id must be a UUID")
    try:
        return str(uuid.UUID(value.strip()))
    except ValueError as exc:
        raise ValueError("device_id must be a UUID") from exc


class AdminLoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


class CustomerCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    contact_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=60)
    email: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)


class CustomerPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    contact_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=60)
    email: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None


class LicenceCreateRequest(BaseModel):
    customer_id: uuid.UUID
    expires_at: datetime
    max_devices: int = Field(default=5, ge=1, le=100)
    offline_grace_days: int = Field(default=7, ge=0, le=90)
    notes: str | None = Field(default=None, max_length=2000)


class LicencePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expires_at: datetime | None = None
    max_devices: int | None = Field(default=None, ge=1, le=100)
    offline_grace_days: int | None = Field(default=None, ge=0, le=90)
    notes: str | None = Field(default=None, max_length=2000)


class RenewRequest(BaseModel):
    days: int = Field(ge=1, le=3650)


class LimitsRequest(BaseModel):
    max_devices: int | None = Field(default=None, ge=1, le=100)
    offline_grace_days: int | None = Field(default=None, ge=0, le=90)


class ApproveReplacementRequest(BaseModel):
    replace_device_id: uuid.UUID


class DeviceActivateRequest(BaseModel):
    activation_key: str = Field(min_length=8, max_length=200)
    device_id: str = Field(min_length=36, max_length=36)
    fingerprint_hash: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    public_key: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-fA-F]{64}$")
    display_name: str = Field(min_length=1, max_length=160)
    os_version: str = Field(default="", max_length=160)
    app_version: str = Field(default="", max_length=60)
    request_timestamp: str = Field(min_length=10, max_length=40)
    request_signature: str = Field(min_length=64, max_length=256)

    @field_validator("device_id")
    @classmethod
    def _check_device_id(cls, value: str) -> str:
        return _canonical_device_id(value)
