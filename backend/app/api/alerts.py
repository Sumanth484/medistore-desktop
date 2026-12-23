"""Stock alert endpoints: low stock, expiry windows and non-moving stock."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Request

from app.api.alerts_schemas import AlertsOut, ExpiryAlertOut, LowStockOut, NonMovingOut
from app.api.deps import CurrentUser, DbSession
from app.config import Settings
from app.domain.alerts import get_alerts

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=AlertsOut)
def get_alerts_endpoint(
    _user: CurrentUser,
    request: Request,
    session: DbSession,
    as_of: date | None = None,
) -> AlertsOut:
    settings: Settings = request.app.state.settings
    result = get_alerts(
        session,
        as_of=as_of,
        low_stock_threshold_base=settings.low_stock_threshold_base,
    )
    return AlertsOut(
        as_of=result.as_of,
        low_stock_threshold_base=result.low_stock_threshold_base,
        low_stock=[
            LowStockOut(
                product_id=row.product_id,
                product_name=row.product_name,
                total_qty_base=row.total_qty_base,
                threshold_base=row.threshold_base,
            )
            for row in result.low_stock
        ],
        expired=[
            ExpiryAlertOut(
                batch_id=row.batch_id,
                product_id=row.product_id,
                product_name=row.product_name,
                batch_no=row.batch_no,
                expiry_date=row.expiry_date,
                qty_on_hand=row.qty_on_hand,
                days_left=row.days_left,
                bucket=row.bucket,
            )
            for row in result.expired
        ],
        expiring_30=[
            ExpiryAlertOut(
                batch_id=row.batch_id,
                product_id=row.product_id,
                product_name=row.product_name,
                batch_no=row.batch_no,
                expiry_date=row.expiry_date,
                qty_on_hand=row.qty_on_hand,
                days_left=row.days_left,
                bucket=row.bucket,
            )
            for row in result.expiring_30
        ],
        expiring_60=[
            ExpiryAlertOut(
                batch_id=row.batch_id,
                product_id=row.product_id,
                product_name=row.product_name,
                batch_no=row.batch_no,
                expiry_date=row.expiry_date,
                qty_on_hand=row.qty_on_hand,
                days_left=row.days_left,
                bucket=row.bucket,
            )
            for row in result.expiring_60
        ],
        expiring_90=[
            ExpiryAlertOut(
                batch_id=row.batch_id,
                product_id=row.product_id,
                product_name=row.product_name,
                batch_no=row.batch_no,
                expiry_date=row.expiry_date,
                qty_on_hand=row.qty_on_hand,
                days_left=row.days_left,
                bucket=row.bucket,
            )
            for row in result.expiring_90
        ],
        non_moving=[
            NonMovingOut(
                batch_id=row.batch_id,
                product_id=row.product_id,
                product_name=row.product_name,
                batch_no=row.batch_no,
                expiry_date=row.expiry_date,
                qty_on_hand=row.qty_on_hand,
                days_without_sale=row.days_without_sale,
                bucket=row.bucket,
            )
            for row in result.non_moving
        ],
    )
