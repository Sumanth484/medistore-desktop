"""Request and response bodies for cash shifts and cash movements."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CashShiftOpenRequest(BaseModel):
    counter_name: str = Field(default="Main", min_length=1, max_length=40)
    opening_float_paise: int = Field(default=0, ge=0)


class CashShiftCloseRequest(BaseModel):
    counted_cash_paise: int = Field(ge=0)
    closing_note: str | None = Field(default=None, max_length=200)


class CashMovementCreateRequest(BaseModel):
    movement_type: str = Field(min_length=1, max_length=20)
    amount_paise: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=200)
    reference: str | None = Field(default=None, max_length=60)
    happened_at: datetime | None = None


class CashMovementOut(BaseModel):
    id: uuid.UUID
    shift_id: uuid.UUID
    movement_type: str
    amount_paise: int
    happened_at: datetime
    reason: str
    reference: str | None
    created_by: uuid.UUID | None
    created_at: datetime


class CashShiftOut(BaseModel):
    id: uuid.UUID
    counter_name: str
    status: str
    opening_float_paise: int
    opened_by: uuid.UUID | None
    opened_by_username: str | None
    opened_at: datetime
    closed_by: uuid.UUID | None
    closed_by_username: str | None
    closed_at: datetime | None
    cash_sales_paise: int
    cash_refunds_paise: int
    expenses_paise: int
    withdrawals_paise: int
    expected_cash_paise: int | None
    counted_cash_paise: int | None
    difference_paise: int | None
    closing_note: str | None
