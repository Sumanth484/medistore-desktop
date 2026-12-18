"""Request and response bodies for stock batches, ledger and adjustments."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class BatchCreateRequest(BaseModel):
    product_id: uuid.UUID
    batch_no: str = Field(min_length=1, max_length=40)
    expiry_date: date
    mrp_paise: int = Field(ge=1)
    purchase_rate_paise: int = Field(default=0, ge=0)
    opening_qty_base: int = Field(default=0, ge=0)
    rack: str | None = Field(default=None, max_length=20)


class BatchUpdateRequest(BaseModel):
    mrp_paise: int | None = Field(default=None, ge=1)
    purchase_rate_paise: int | None = Field(default=None, ge=0)
    rack: str | None = Field(default=None, max_length=20)


class BatchOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    mrp_paise: int
    purchase_rate_paise: int
    qty_on_hand: int
    rack: str | None
    is_quarantined: bool
    quarantine_reason: str | None
    quarantined_at: datetime | None


class LedgerOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_id: uuid.UUID
    batch_no: str
    movement_type: str
    quantity_delta: int
    balance_after: int
    reference_type: str | None
    reference_id: str | None
    reason: str | None
    created_by: uuid.UUID | None
    created_at: datetime


class StockAdjustmentRequest(BaseModel):
    batch_id: uuid.UUID
    quantity_delta: int
    reason: str = Field(min_length=1, max_length=200)
    reason_code: str = Field(default="other", min_length=1, max_length=30)


class BatchQuarantineRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=200)


class BatchReleaseRequest(BaseModel):
    note: str | None = Field(default=None, max_length=200)


class StockCountCreateRequest(BaseModel):
    rack: str = Field(min_length=1, max_length=40)
    note: str | None = Field(default=None, max_length=200)


class StockCountLineCountRequest(BaseModel):
    line_id: uuid.UUID
    counted_qty_base: int = Field(ge=0)


class StockCountCountRequest(BaseModel):
    lines: list[StockCountLineCountRequest] = Field(min_length=1)


class StockCountLineOut(BaseModel):
    id: uuid.UUID
    batch_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date | None
    rack: str | None
    system_qty_base: int
    counted_qty_base: int | None
    difference_qty_base: int | None


class StockCountOut(BaseModel):
    id: uuid.UUID
    rack: str
    status: str
    note: str | None
    created_by: uuid.UUID | None
    created_at: datetime
    counted_by: uuid.UUID | None
    counted_at: datetime | None
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    reconciled_by: uuid.UUID | None
    reconciled_at: datetime | None
    difference_units: int
    difference_value_paise: int
    lines: list[StockCountLineOut]


class RecallPurchaseOut(BaseModel):
    invoice_no: str
    supplier_name: str
    supplier_invoice_no: str
    invoice_date: date
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    quantity_base: int
    free_qty_base: int


class RecallSaleOut(BaseModel):
    invoice_no: str
    sale_date: date
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    quantity_base: int
    customer_name: str | None
    customer_phone: str | None


class RecallResultOut(BaseModel):
    query: str
    batches: list[BatchOut]
    purchases: list[RecallPurchaseOut]
    sales: list[RecallSaleOut]
