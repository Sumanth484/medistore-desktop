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


class BatchUpdateRequest(BaseModel):
    mrp_paise: int | None = Field(default=None, ge=1)
    purchase_rate_paise: int | None = Field(default=None, ge=0)


class BatchOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    mrp_paise: int
    purchase_rate_paise: int
    qty_on_hand: int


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
