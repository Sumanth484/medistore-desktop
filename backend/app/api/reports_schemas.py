"""Response models for report endpoints."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel


class SalesSummaryOut(BaseModel):
    from_date: date | None
    to_date: date | None
    user_id: uuid.UUID | None
    invoice_count: int
    gross_paise: int
    discount_paise: int
    taxable_paise: int
    tax_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    total_paise: int
    paid_paise: int
    credit_paise: int
    return_count: int
    return_total_paise: int
    return_taxable_paise: int
    return_tax_paise: int


class PurchaseSummaryOut(BaseModel):
    from_date: date | None
    to_date: date | None
    supplier_id: uuid.UUID | None
    invoice_count: int
    subtotal_paise: int
    tax_paise: int
    total_paise: int
    return_count: int
    return_total_paise: int
    net_purchase_paise: int


class GstRateRowOut(BaseModel):
    rate_basis_points: int
    taxable_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    tax_paise: int


class GstSummaryOut(BaseModel):
    from_date: date | None
    to_date: date | None
    output_rows: list[GstRateRowOut]
    input_rows: list[GstRateRowOut]
    output_tax_paise: int
    input_tax_paise: int
    net_tax_paise: int


class ProfitSummaryOut(BaseModel):
    from_date: date | None
    to_date: date | None
    sales_taxable_paise: int
    returns_taxable_paise: int
    net_revenue_paise: int
    cost_of_goods_sold_paise: int
    returns_cost_paise: int
    net_cost_paise: int
    gross_profit_paise: int
    expenses_paise: int
    net_profit_paise: int


class StaffSalesRowOut(BaseModel):
    user_id: uuid.UUID | None
    username: str
    invoice_count: int
    gross_paise: int
    discount_paise: int
    taxable_paise: int
    tax_paise: int
    total_paise: int
    credit_paise: int


class StockValuationRowOut(BaseModel):
    batch_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    qty_on_hand: int
    purchase_rate_paise: int
    value_paise: int
    is_quarantined: bool
    is_expired: bool


class StockValuationOut(BaseModel):
    as_of: date
    rows: list[StockValuationRowOut]
    total_qty_base: int
    total_value_paise: int
