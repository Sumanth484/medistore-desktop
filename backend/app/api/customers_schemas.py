"""Request and response bodies for customers, credit ledger and collections."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class CustomerCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=1, max_length=30)
    credit_limit_paise: int = Field(default=0, ge=0)


class CustomerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, min_length=1, max_length=30)
    credit_limit_paise: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class CustomerOut(BaseModel):
    id: uuid.UUID
    name: str
    phone: str
    credit_limit_paise: int
    balance_paise: int
    available_credit_paise: int
    is_active: bool


class CustomerPaymentCreateRequest(BaseModel):
    amount_paise: int = Field(ge=1)
    received_on: date
    mode: str = Field(min_length=1, max_length=20)
    reference: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=200)


class CustomerPaymentOut(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    amount_paise: int
    received_on: date
    mode: str
    reference: str | None
    note: str | None


class CustomerLedgerOut(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    entry_type: str
    entry_date: date
    amount_paise: int
    balance_after: int
    reference_type: str | None
    reference_id: str | None
    note: str | None
    created_by: uuid.UUID | None
    created_at: datetime


class CustomerAgeingOut(BaseModel):
    customer_id: uuid.UUID
    customer_name: str
    phone: str
    outstanding_paise: int
    current_paise: int
    days_31_60_paise: int
    days_61_90_paise: int
    over_90_paise: int
    as_of: date
