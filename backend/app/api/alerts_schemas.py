"""Response models for stock alerts."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel


class LowStockOut(BaseModel):
    product_id: uuid.UUID
    product_name: str
    total_qty_base: int
    threshold_base: int


class ExpiryAlertOut(BaseModel):
    batch_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    qty_on_hand: int
    days_left: int
    bucket: str


class NonMovingOut(BaseModel):
    batch_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    qty_on_hand: int
    days_without_sale: int
    bucket: str


class AlertsOut(BaseModel):
    as_of: date
    low_stock_threshold_base: int
    low_stock: list[LowStockOut]
    expired: list[ExpiryAlertOut]
    expiring_30: list[ExpiryAlertOut]
    expiring_60: list[ExpiryAlertOut]
    expiring_90: list[ExpiryAlertOut]
    non_moving: list[NonMovingOut]
