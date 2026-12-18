"""Request and response bodies for suppliers, purchases, payments and dues."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel, Field


class SupplierCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    gstin: str | None = Field(default=None, max_length=15)
    address: str | None = Field(default=None, max_length=300)


class SupplierUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    gstin: str | None = Field(default=None, max_length=15)
    address: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None


class SupplierOut(BaseModel):
    id: uuid.UUID
    name: str
    phone: str | None
    gstin: str | None
    address: str | None
    is_active: bool
    balance_paise: int


class PurchaseLineRequest(BaseModel):
    product_id: uuid.UUID
    batch_no: str = Field(min_length=1, max_length=40)
    expiry_date: date
    mrp_paise: int = Field(ge=1)
    quantity_base: int = Field(ge=1)
    free_qty_base: int = Field(default=0, ge=0)
    purchase_rate_paise: int = Field(ge=0)
    gst_rate_basis_points: int = Field(ge=0, le=10000)


class PurchaseInvoiceCreateRequest(BaseModel):
    supplier_id: uuid.UUID
    supplier_invoice_no: str = Field(min_length=1, max_length=60)
    invoice_date: date
    lines: list[PurchaseLineRequest] = Field(min_length=1)


class PurchaseInvoiceLineOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_id: uuid.UUID
    batch_no: str
    expiry_date: date
    quantity_base: int
    free_qty_base: int
    purchase_rate_paise: int
    gst_rate_basis_points: int
    line_total_paise: int
    tax_amount_paise: int
    total_paise: int
    effective_cost_paise: int


class PurchaseInvoiceOut(BaseModel):
    id: uuid.UUID
    invoice_no: str
    supplier_id: uuid.UUID
    supplier_name: str
    supplier_invoice_no: str
    invoice_date: date
    subtotal_paise: int
    tax_paise: int
    total_paise: int
    lines: list[PurchaseInvoiceLineOut]


class SupplierPaymentCreateRequest(BaseModel):
    amount_paise: int = Field(ge=1)
    paid_on: date
    mode: str = Field(min_length=1, max_length=20)
    reference: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=200)


class SupplierPaymentOut(BaseModel):
    id: uuid.UUID
    supplier_id: uuid.UUID
    amount_paise: int
    paid_on: date
    mode: str
    reference: str | None
    note: str | None


class PurchaseReturnLineRequest(BaseModel):
    invoice_line_id: uuid.UUID
    quantity_base: int = Field(ge=1)


class PurchaseReturnCreateRequest(BaseModel):
    invoice_id: uuid.UUID
    return_date: date
    reason: str = Field(min_length=1, max_length=200)
    lines: list[PurchaseReturnLineRequest] = Field(min_length=1)


class PurchaseReturnLineOut(BaseModel):
    id: uuid.UUID
    invoice_line_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_id: uuid.UUID
    quantity_base: int
    line_total_paise: int
    tax_amount_paise: int
    total_paise: int


class PurchaseReturnOut(BaseModel):
    id: uuid.UUID
    debit_note_no: str
    supplier_id: uuid.UUID
    supplier_name: str
    invoice_id: uuid.UUID
    return_date: date
    total_paise: int
    reason: str
    lines: list[PurchaseReturnLineOut]


class SupplierAgeingOut(BaseModel):
    supplier_id: uuid.UUID
    supplier_name: str
    outstanding_paise: int
    current_paise: int
    days_31_60_paise: int
    days_61_90_paise: int
    over_90_paise: int
    as_of: date
