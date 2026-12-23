"""Stock alerts: low stock, expiry windows and non-moving batches.

Alerts are read-only views over the current stock. They never change any row.
Expiry windows are 30, 60 and 90 days from the as-of date. A batch is
non-moving when it still has stock and has no sale in the last 90 or 180 days.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.common.clock import to_utc, utc_now
from app.db.models import Batch, Product, StockLedger

NEAR_EXPIRY_DAYS = 90
NON_MOVING_DAYS = 90


@dataclass(frozen=True)
class LowStockRow:
    product_id: uuid.UUID
    product_name: str
    total_qty_base: int
    threshold_base: int


@dataclass(frozen=True)
class ExpiryRow:
    batch_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    qty_on_hand: int
    days_left: int
    bucket: str


@dataclass(frozen=True)
class NonMovingRow:
    batch_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    qty_on_hand: int
    days_without_sale: int
    bucket: str


@dataclass(frozen=True)
class AlertsResult:
    as_of: date
    low_stock_threshold_base: int
    low_stock: list[LowStockRow]
    expired: list[ExpiryRow]
    expiring_30: list[ExpiryRow]
    expiring_60: list[ExpiryRow]
    expiring_90: list[ExpiryRow]
    non_moving: list[NonMovingRow]


def low_stock(session: Session, threshold_base: int) -> list[LowStockRow]:
    """Active products whose sellable stock is below the threshold."""
    sellable = func.coalesce(
        func.sum(func.iif(Batch.is_quarantined.is_(False), Batch.qty_on_hand, 0)), 0
    )
    rows = session.execute(
        select(Product.id, Product.name, sellable)
        .outerjoin(Batch, Batch.product_id == Product.id)
        .where(Product.is_active.is_(True))
        .group_by(Product.id, Product.name)
    ).all()
    result = [
        LowStockRow(
            product_id=product_id,
            product_name=name,
            total_qty_base=int(total),
            threshold_base=threshold_base,
        )
        for product_id, name, total in rows
        if int(total) < threshold_base
    ]
    result.sort(key=lambda row: (row.total_qty_base, row.product_name.lower()))
    return result


def expiry_alerts(session: Session, as_of: date) -> dict[str, list[ExpiryRow]]:
    """Batches with stock that are expired or expire within 90 days."""
    cutoff = as_of + timedelta(days=NEAR_EXPIRY_DAYS)
    rows = session.execute(
        select(
            Batch.id,
            Batch.product_id,
            Product.name,
            Batch.batch_no,
            Batch.expiry_date,
            Batch.qty_on_hand,
        )
        .join(Product, Product.id == Batch.product_id)
        .where(Batch.qty_on_hand > 0, Batch.expiry_date <= cutoff)
        .order_by(Batch.expiry_date, Batch.batch_no, Batch.id)
    ).all()
    groups: dict[str, list[ExpiryRow]] = {
        "expired": [],
        "days_30": [],
        "days_60": [],
        "days_90": [],
    }
    for batch_id, product_id, name, batch_no, expiry_date, qty in rows:
        days_left = (expiry_date - as_of).days
        if days_left < 0:
            bucket = "expired"
        elif days_left <= 30:
            bucket = "days_30"
        elif days_left <= 60:
            bucket = "days_60"
        else:
            bucket = "days_90"
        groups[bucket].append(
            ExpiryRow(
                batch_id=batch_id,
                product_id=product_id,
                product_name=name,
                batch_no=batch_no,
                expiry_date=expiry_date,
                qty_on_hand=qty,
                days_left=days_left,
                bucket=bucket,
            )
        )
    return groups


def non_moving(session: Session, as_of: date) -> list[NonMovingRow]:
    """Batches with stock that have no sale in the last 90 or 180 days."""
    last_sale = (
        select(
            StockLedger.batch_id.label("batch_id"),
            func.max(StockLedger.created_at).label("last_sale_at"),
        )
        .where(StockLedger.movement_type == "sale")
        .group_by(StockLedger.batch_id)
        .subquery()
    )
    rows = session.execute(
        select(
            Batch.id,
            Batch.product_id,
            Product.name,
            Batch.batch_no,
            Batch.expiry_date,
            Batch.qty_on_hand,
            Batch.created_at,
            last_sale.c.last_sale_at,
        )
        .join(Product, Product.id == Batch.product_id)
        .outerjoin(last_sale, last_sale.c.batch_id == Batch.id)
        .where(Batch.qty_on_hand > 0)
        .order_by(Batch.expiry_date, Batch.batch_no, Batch.id)
    ).all()
    result: list[NonMovingRow] = []
    for batch_id, product_id, name, batch_no, expiry_date, qty, created_at, last_sale_at in rows:
        reference = to_utc(last_sale_at if last_sale_at is not None else created_at).date()
        days = (as_of - reference).days
        if days > 180:
            bucket = "over_180"
        elif days > NON_MOVING_DAYS:
            bucket = "over_90"
        else:
            continue
        result.append(
            NonMovingRow(
                batch_id=batch_id,
                product_id=product_id,
                product_name=name,
                batch_no=batch_no,
                expiry_date=expiry_date,
                qty_on_hand=qty,
                days_without_sale=days,
                bucket=bucket,
            )
        )
    return result


def get_alerts(
    session: Session,
    *,
    as_of: date | None = None,
    low_stock_threshold_base: int = 10,
) -> AlertsResult:
    """Build all stock alert lists for one day."""
    day = as_of or utc_now().date()
    expiry = expiry_alerts(session, day)
    return AlertsResult(
        as_of=day,
        low_stock_threshold_base=low_stock_threshold_base,
        low_stock=low_stock(session, low_stock_threshold_base),
        expired=expiry["expired"],
        expiring_30=expiry["days_30"],
        expiring_60=expiry["days_60"],
        expiring_90=expiry["days_90"],
        non_moving=non_moving(session, day),
    )
