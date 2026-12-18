"""Request and response bodies for the catalogue, tax rates and number series."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class ManufacturerCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ManufacturerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None


class ManufacturerOut(BaseModel):
    id: uuid.UUID
    name: str
    is_active: bool


class SaltCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class SaltUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None


class SaltOut(BaseModel):
    id: uuid.UUID
    name: str
    is_active: bool


class TaxRateCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    rate_basis_points: int = Field(ge=0, le=10000)
    effective_from: date
    effective_to: date | None = None


class TaxRateUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    effective_to: date | None = None


class TaxRateOut(BaseModel):
    id: uuid.UUID
    name: str
    rate_basis_points: int
    effective_from: date
    effective_to: date | None


class NumberSeriesCreateRequest(BaseModel):
    doc_type: str = Field(min_length=2, max_length=30)
    financial_year: str | None = None
    prefix: str = Field(default="", max_length=20)
    next_number: int = Field(default=1, ge=1)
    width: int = Field(default=4, ge=1, le=10)


class NumberSeriesUpdateRequest(BaseModel):
    prefix: str | None = Field(default=None, max_length=20)
    width: int | None = Field(default=None, ge=1, le=10)
    next_number: int | None = Field(default=None, ge=1)


class NumberSeriesOut(BaseModel):
    id: uuid.UUID
    doc_type: str
    financial_year: str
    prefix: str
    next_number: int
    width: int


class ProductSaltInput(BaseModel):
    salt_id: uuid.UUID
    strength: str = Field(min_length=1, max_length=40)


class ProductSaltOut(BaseModel):
    salt_id: uuid.UUID
    salt_name: str
    strength: str


class PackUnitCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    factor: int = Field(ge=1)
    barcode: str | None = Field(default=None, max_length=40)


class PackUnitUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=30)
    factor: int | None = Field(default=None, ge=1)
    barcode: str | None = Field(default=None, max_length=40)


class PackUnitOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    name: str
    factor: int
    barcode: str | None


class ProductCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    product_type: Literal["medicine", "other"] = "medicine"
    manufacturer_id: uuid.UUID | None = None
    base_unit: str = Field(min_length=1, max_length=20)
    hsn_code: str | None = None
    schedule: str | None = None
    gst_rate_basis_points: int = Field(ge=0, le=10000)
    salts: list[ProductSaltInput] = Field(default_factory=list)
    pack_units: list[PackUnitCreateRequest] = Field(default_factory=list)


class ProductUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    manufacturer_id: uuid.UUID | None = None
    base_unit: str | None = Field(default=None, min_length=1, max_length=20)
    hsn_code: str | None = None
    schedule: str | None = None
    gst_rate_basis_points: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None
    salts: list[ProductSaltInput] | None = None


class ProductOut(BaseModel):
    id: uuid.UUID
    name: str
    product_type: str
    manufacturer_id: uuid.UUID | None
    manufacturer_name: str | None
    base_unit: str
    hsn_code: str | None
    schedule: str | None
    gst_rate_basis_points: int
    is_active: bool
    salts: list[ProductSaltOut]
    pack_units: list[PackUnitOut]


class DuplicateProductOut(BaseModel):
    id: uuid.UUID
    name: str
    manufacturer_name: str | None
    is_active: bool


class BarcodeLookupOut(BaseModel):
    product: ProductOut
    pack_unit: PackUnitOut
