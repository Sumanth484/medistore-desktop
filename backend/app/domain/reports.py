"""Report queries over sales, purchases, GST, stock and profit.

All money is integer paise. Reports read committed data and never change it.
The profit report is a management view: cost of goods sold uses the batch
purchase rate, and expenses are cash expenses recorded in cash shifts.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Batch,
    CashMovement,
    Product,
    PurchaseInvoice,
    PurchaseInvoiceLine,
    PurchaseReturn,
    PurchaseReturnLine,
    SaleInvoice,
    SaleInvoiceLine,
    SaleReturn,
    SaleReturnLine,
    User,
)
from app.domain.errors import InvalidInputError


def validate_date_range(from_date: date | None, to_date: date | None) -> None:
    """Reject a reversed date range."""
    if from_date is not None and to_date is not None and from_date > to_date:
        raise InvalidInputError("from_date must be on or before to_date.")


def _day_bounds(from_date: date | None, to_date: date | None) -> tuple[datetime, datetime] | None:
    if from_date is None and to_date is None:
        return None
    start_day = from_date or date(2000, 1, 1)
    end_day = to_date or date(2100, 1, 1)
    start = datetime.combine(start_day, time.min, tzinfo=UTC)
    end = datetime.combine(end_day + timedelta(days=1), time.min, tzinfo=UTC)
    return start, end


@dataclass(frozen=True)
class SalesSummary:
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


def sales_summary(
    session: Session,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    user_id: uuid.UUID | None = None,
) -> SalesSummary:
    """Totals of finalised bills and credit notes in the date range."""
    validate_date_range(from_date, to_date)
    stmt = select(
        func.count(SaleInvoice.id),
        func.coalesce(func.sum(SaleInvoice.gross_paise), 0),
        func.coalesce(func.sum(SaleInvoice.discount_paise), 0),
        func.coalesce(func.sum(SaleInvoice.taxable_paise), 0),
        func.coalesce(func.sum(SaleInvoice.tax_paise), 0),
        func.coalesce(func.sum(SaleInvoice.cgst_paise), 0),
        func.coalesce(func.sum(SaleInvoice.sgst_paise), 0),
        func.coalesce(func.sum(SaleInvoice.igst_paise), 0),
        func.coalesce(func.sum(SaleInvoice.total_paise), 0),
        func.coalesce(func.sum(SaleInvoice.paid_paise), 0),
    ).where(SaleInvoice.status == "finalised")
    if from_date is not None:
        stmt = stmt.where(SaleInvoice.sale_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(SaleInvoice.sale_date <= to_date)
    if user_id is not None:
        stmt = stmt.where(SaleInvoice.created_by == user_id)
    row = session.execute(stmt).one()
    count, gross, discount, taxable, tax, cgst, sgst, igst, total, paid = (
        int(value or 0) for value in row
    )
    return_stmt = (
        select(
            func.count(SaleReturn.id),
            func.coalesce(func.sum(SaleReturn.total_paise), 0),
            func.coalesce(func.sum(SaleReturn.taxable_paise), 0),
            func.coalesce(func.sum(SaleReturn.tax_paise), 0),
        )
        .join(SaleInvoice, SaleInvoice.id == SaleReturn.invoice_id)
        .where(SaleInvoice.status == "finalised")
    )
    if from_date is not None:
        return_stmt = return_stmt.where(SaleReturn.return_date >= from_date)
    if to_date is not None:
        return_stmt = return_stmt.where(SaleReturn.return_date <= to_date)
    if user_id is not None:
        return_stmt = return_stmt.where(SaleInvoice.created_by == user_id)
    return_count, return_total, return_taxable, return_tax = (
        int(value or 0) for value in session.execute(return_stmt).one()
    )
    return SalesSummary(
        from_date=from_date,
        to_date=to_date,
        user_id=user_id,
        invoice_count=count,
        gross_paise=gross,
        discount_paise=discount,
        taxable_paise=taxable,
        tax_paise=tax,
        cgst_paise=cgst,
        sgst_paise=sgst,
        igst_paise=igst,
        total_paise=total,
        paid_paise=paid,
        credit_paise=max(total - paid, 0),
        return_count=return_count,
        return_total_paise=return_total,
        return_taxable_paise=return_taxable,
        return_tax_paise=return_tax,
    )


@dataclass(frozen=True)
class PurchaseSummary:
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


def purchase_summary(
    session: Session,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    supplier_id: uuid.UUID | None = None,
) -> PurchaseSummary:
    """Totals of purchase invoices and purchase returns in the date range."""
    validate_date_range(from_date, to_date)
    stmt = select(
        func.count(PurchaseInvoice.id),
        func.coalesce(func.sum(PurchaseInvoice.subtotal_paise), 0),
        func.coalesce(func.sum(PurchaseInvoice.tax_paise), 0),
        func.coalesce(func.sum(PurchaseInvoice.total_paise), 0),
    )
    return_stmt = select(
        func.count(PurchaseReturn.id),
        func.coalesce(func.sum(PurchaseReturn.total_paise), 0),
    )
    if from_date is not None:
        stmt = stmt.where(PurchaseInvoice.invoice_date >= from_date)
        return_stmt = return_stmt.where(PurchaseReturn.return_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(PurchaseInvoice.invoice_date <= to_date)
        return_stmt = return_stmt.where(PurchaseReturn.return_date <= to_date)
    if supplier_id is not None:
        stmt = stmt.where(PurchaseInvoice.supplier_id == supplier_id)
        return_stmt = return_stmt.where(PurchaseReturn.supplier_id == supplier_id)
    count, subtotal, tax, total = (int(value or 0) for value in session.execute(stmt).one())
    return_count, return_total = (int(value or 0) for value in session.execute(return_stmt).one())
    return PurchaseSummary(
        from_date=from_date,
        to_date=to_date,
        supplier_id=supplier_id,
        invoice_count=count,
        subtotal_paise=subtotal,
        tax_paise=tax,
        total_paise=total,
        return_count=return_count,
        return_total_paise=return_total,
        net_purchase_paise=total - return_total,
    )


@dataclass(frozen=True)
class GstRateRow:
    rate_basis_points: int
    taxable_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    tax_paise: int


@dataclass(frozen=True)
class GstSummary:
    from_date: date | None
    to_date: date | None
    output_rows: list[GstRateRow]
    input_rows: list[GstRateRow]
    output_tax_paise: int
    input_tax_paise: int
    net_tax_paise: int


def gst_summary(
    session: Session,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> GstSummary:
    """Output GST on finalised sales (less credit notes) and input GST on purchases."""
    validate_date_range(from_date, to_date)
    output: dict[int, list[int]] = {}
    sale_stmt = (
        select(
            SaleInvoiceLine.gst_rate_basis_points,
            func.coalesce(func.sum(SaleInvoiceLine.taxable_paise), 0),
            func.coalesce(func.sum(SaleInvoiceLine.cgst_paise), 0),
            func.coalesce(func.sum(SaleInvoiceLine.sgst_paise), 0),
            func.coalesce(func.sum(SaleInvoiceLine.igst_paise), 0),
            func.coalesce(func.sum(SaleInvoiceLine.tax_paise), 0),
        )
        .join(SaleInvoice, SaleInvoice.id == SaleInvoiceLine.invoice_id)
        .where(SaleInvoice.status == "finalised")
        .group_by(SaleInvoiceLine.gst_rate_basis_points)
    )
    return_stmt = (
        select(
            SaleReturnLine.gst_rate_basis_points,
            func.coalesce(func.sum(SaleReturnLine.taxable_paise), 0),
            func.coalesce(func.sum(SaleReturnLine.cgst_paise), 0),
            func.coalesce(func.sum(SaleReturnLine.sgst_paise), 0),
            func.coalesce(func.sum(SaleReturnLine.igst_paise), 0),
            func.coalesce(func.sum(SaleReturnLine.tax_paise), 0),
        )
        .join(SaleReturn, SaleReturn.id == SaleReturnLine.return_id)
        .group_by(SaleReturnLine.gst_rate_basis_points)
    )
    purchase_stmt = (
        select(
            PurchaseInvoiceLine.gst_rate_basis_points,
            func.coalesce(func.sum(PurchaseInvoiceLine.line_total_paise), 0),
            func.coalesce(func.sum(PurchaseInvoiceLine.tax_amount_paise), 0),
        )
        .join(PurchaseInvoice, PurchaseInvoice.id == PurchaseInvoiceLine.invoice_id)
        .group_by(PurchaseInvoiceLine.gst_rate_basis_points)
    )
    purchase_return_stmt = (
        select(
            PurchaseInvoiceLine.gst_rate_basis_points,
            func.coalesce(func.sum(PurchaseReturnLine.line_total_paise), 0),
            func.coalesce(func.sum(PurchaseReturnLine.tax_amount_paise), 0),
        )
        .join(PurchaseReturn, PurchaseReturn.id == PurchaseReturnLine.return_id)
        .join(
            PurchaseInvoiceLine,
            PurchaseInvoiceLine.id == PurchaseReturnLine.invoice_line_id,
        )
        .group_by(PurchaseInvoiceLine.gst_rate_basis_points)
    )
    if from_date is not None:
        sale_stmt = sale_stmt.where(SaleInvoice.sale_date >= from_date)
        return_stmt = return_stmt.where(SaleReturn.return_date >= from_date)
        purchase_stmt = purchase_stmt.where(PurchaseInvoice.invoice_date >= from_date)
        purchase_return_stmt = purchase_return_stmt.where(PurchaseReturn.return_date >= from_date)
    if to_date is not None:
        sale_stmt = sale_stmt.where(SaleInvoice.sale_date <= to_date)
        return_stmt = return_stmt.where(SaleReturn.return_date <= to_date)
        purchase_stmt = purchase_stmt.where(PurchaseInvoice.invoice_date <= to_date)
        purchase_return_stmt = purchase_return_stmt.where(PurchaseReturn.return_date <= to_date)

    def _num(value: object) -> int:
        return int(str(value)) if value is not None else 0

    def _add(bucket: dict[int, list[int]], rate: object, values: list[object], sign: int) -> None:
        rate_int = _num(rate)
        current = bucket.setdefault(rate_int, [0, 0, 0, 0, 0])
        for index, value in enumerate(values):
            current[index] += sign * _num(value)

    for rate, taxable, cgst, sgst, igst, tax in session.execute(sale_stmt).all():
        _add(output, rate, [taxable, cgst, sgst, igst, tax], 1)
    for rate, taxable, cgst, sgst, igst, tax in session.execute(return_stmt).all():
        _add(output, rate, [taxable, cgst, sgst, igst, tax], -1)
    input_bucket: dict[int, list[int]] = {}
    for rate, taxable, tax in session.execute(purchase_stmt).all():
        _add(input_bucket, rate, [taxable, 0, 0, 0, tax], 1)
    for rate, taxable, tax in session.execute(purchase_return_stmt).all():
        _add(input_bucket, rate, [taxable, 0, 0, 0, tax], -1)

    output_rows = [
        GstRateRow(
            rate_basis_points=rate,
            taxable_paise=values[0],
            cgst_paise=values[1],
            sgst_paise=values[2],
            igst_paise=values[3],
            tax_paise=values[4],
        )
        for rate, values in sorted(output.items())
    ]
    input_rows = [
        GstRateRow(
            rate_basis_points=rate,
            taxable_paise=values[0],
            cgst_paise=0,
            sgst_paise=0,
            igst_paise=values[4],
            tax_paise=values[4],
        )
        for rate, values in sorted(input_bucket.items())
    ]
    output_tax = sum(row.tax_paise for row in output_rows)
    input_tax = sum(row.tax_paise for row in input_rows)
    return GstSummary(
        from_date=from_date,
        to_date=to_date,
        output_rows=output_rows,
        input_rows=input_rows,
        output_tax_paise=output_tax,
        input_tax_paise=input_tax,
        net_tax_paise=output_tax - input_tax,
    )


@dataclass(frozen=True)
class ProfitSummary:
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


def profit_summary(
    session: Session,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> ProfitSummary:
    """Management profit view: net revenue less batch cost and cash expenses."""
    validate_date_range(from_date, to_date)
    sales = sales_summary(session, from_date=from_date, to_date=to_date)
    cost_stmt = (
        select(
            func.coalesce(func.sum(SaleInvoiceLine.quantity_base * Batch.purchase_rate_paise), 0)
        )
        .join(SaleInvoice, SaleInvoice.id == SaleInvoiceLine.invoice_id)
        .join(Batch, Batch.id == SaleInvoiceLine.batch_id)
        .where(SaleInvoice.status == "finalised")
    )
    returns_cost_stmt = (
        select(func.coalesce(func.sum(SaleReturnLine.quantity_base * Batch.purchase_rate_paise), 0))
        .join(SaleReturn, SaleReturn.id == SaleReturnLine.return_id)
        .join(Batch, Batch.id == SaleReturnLine.batch_id)
    )
    expense_stmt = select(func.coalesce(func.sum(CashMovement.amount_paise), 0)).where(
        CashMovement.movement_type == "expense"
    )
    if from_date is not None:
        cost_stmt = cost_stmt.where(SaleInvoice.sale_date >= from_date)
        returns_cost_stmt = returns_cost_stmt.where(SaleReturn.return_date >= from_date)
        start = datetime.combine(from_date, time.min, tzinfo=UTC)
        expense_stmt = expense_stmt.where(CashMovement.happened_at >= start)
    if to_date is not None:
        cost_stmt = cost_stmt.where(SaleInvoice.sale_date <= to_date)
        returns_cost_stmt = returns_cost_stmt.where(SaleReturn.return_date <= to_date)
        end = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=UTC)
        expense_stmt = expense_stmt.where(CashMovement.happened_at < end)
    cogs = int(session.scalar(cost_stmt) or 0)
    returns_cost = int(session.scalar(returns_cost_stmt) or 0)
    expenses = int(session.scalar(expense_stmt) or 0)
    net_revenue = sales.taxable_paise - sales.return_taxable_paise
    net_cost = cogs - returns_cost
    gross_profit = net_revenue - net_cost
    return ProfitSummary(
        from_date=from_date,
        to_date=to_date,
        sales_taxable_paise=sales.taxable_paise,
        returns_taxable_paise=sales.return_taxable_paise,
        net_revenue_paise=net_revenue,
        cost_of_goods_sold_paise=cogs,
        returns_cost_paise=returns_cost,
        net_cost_paise=net_cost,
        gross_profit_paise=gross_profit,
        expenses_paise=expenses,
        net_profit_paise=gross_profit - expenses,
    )


@dataclass(frozen=True)
class StaffSalesRow:
    user_id: uuid.UUID | None
    username: str
    invoice_count: int
    gross_paise: int
    discount_paise: int
    taxable_paise: int
    tax_paise: int
    total_paise: int
    credit_paise: int


def staff_sales(
    session: Session,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[StaffSalesRow]:
    """Finalised sales totals for each staff member who created bills."""
    validate_date_range(from_date, to_date)
    stmt = (
        select(
            SaleInvoice.created_by,
            User.username,
            func.count(SaleInvoice.id),
            func.coalesce(func.sum(SaleInvoice.gross_paise), 0),
            func.coalesce(func.sum(SaleInvoice.discount_paise), 0),
            func.coalesce(func.sum(SaleInvoice.taxable_paise), 0),
            func.coalesce(func.sum(SaleInvoice.tax_paise), 0),
            func.coalesce(func.sum(SaleInvoice.total_paise), 0),
            func.coalesce(func.sum(SaleInvoice.paid_paise), 0),
        )
        .outerjoin(User, User.id == SaleInvoice.created_by)
        .where(SaleInvoice.status == "finalised")
        .group_by(SaleInvoice.created_by, User.username)
        .order_by(User.username)
    )
    if from_date is not None:
        stmt = stmt.where(SaleInvoice.sale_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(SaleInvoice.sale_date <= to_date)
    rows: list[StaffSalesRow] = []
    for (
        user_id,
        username,
        count,
        gross,
        discount,
        taxable,
        tax,
        total,
        paid,
    ) in session.execute(stmt).all():
        rows.append(
            StaffSalesRow(
                user_id=user_id,
                username=username or "Unknown",
                invoice_count=int(count),
                gross_paise=int(gross),
                discount_paise=int(discount),
                taxable_paise=int(taxable),
                tax_paise=int(tax),
                total_paise=int(total),
                credit_paise=max(int(total) - int(paid), 0),
            )
        )
    return rows


@dataclass(frozen=True)
class StockValuationRow:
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


@dataclass(frozen=True)
class StockValuation:
    as_of: date
    rows: list[StockValuationRow]
    total_qty_base: int
    total_value_paise: int


def stock_valuation(session: Session, *, as_of: date | None = None) -> StockValuation:
    """Value of all stock on hand at batch cost."""
    day = as_of or datetime.now(UTC).date()
    rows_db = session.execute(
        select(
            Batch.id,
            Batch.product_id,
            Product.name,
            Batch.batch_no,
            Batch.expiry_date,
            Batch.qty_on_hand,
            Batch.purchase_rate_paise,
            Batch.is_quarantined,
        )
        .join(Product, Product.id == Batch.product_id)
        .where(Batch.qty_on_hand > 0)
        .order_by(Product.name, Batch.expiry_date, Batch.batch_no)
    ).all()
    rows: list[StockValuationRow] = []
    for batch_id, product_id, name, batch_no, expiry, qty, rate, quarantined in rows_db:
        rows.append(
            StockValuationRow(
                batch_id=batch_id,
                product_id=product_id,
                product_name=name,
                batch_no=batch_no,
                expiry_date=expiry,
                qty_on_hand=qty,
                purchase_rate_paise=rate,
                value_paise=qty * rate,
                is_quarantined=quarantined,
                is_expired=expiry < day,
            )
        )
    return StockValuation(
        as_of=day,
        rows=rows,
        total_qty_base=sum(row.qty_on_hand for row in rows),
        total_value_paise=sum(row.value_paise for row in rows),
    )
