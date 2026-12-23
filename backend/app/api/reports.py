"""Report endpoints and file exports for sales, purchases, GST, profit and stock."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Response

from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.reports_schemas import (
    GstRateRowOut,
    GstSummaryOut,
    ProfitSummaryOut,
    PurchaseSummaryOut,
    SalesSummaryOut,
    StaffSalesRowOut,
    StockValuationOut,
    StockValuationRowOut,
)
from app.common.clock import utc_now
from app.common.money import format_rupees
from app.domain import reports
from app.domain.auth import AuthContext
from app.domain.errors import NotFoundError, PermissionDeniedError
from app.domain.exports import ExportTable, render_csv, render_pdf, render_xlsx
from app.domain.permissions import PERM_VIEW_COST_AND_PROFIT

router = APIRouter(prefix="/reports", tags=["reports"])

CostUser = Annotated[AuthContext, Depends(require_permission(PERM_VIEW_COST_AND_PROFIT))]

REPORT_NAMES = frozenset(
    {
        "sales-summary",
        "purchases-summary",
        "gst-summary",
        "profit",
        "stock-valuation",
        "staff-sales",
    }
)
COST_REPORTS = frozenset({"profit", "stock-valuation"})


def _rate_label(rate_basis_points: int) -> str:
    return f"{rate_basis_points / 100:.2f}%"


def _gst_rate_out(row: reports.GstRateRow) -> GstRateRowOut:
    return GstRateRowOut(
        rate_basis_points=row.rate_basis_points,
        taxable_paise=row.taxable_paise,
        cgst_paise=row.cgst_paise,
        sgst_paise=row.sgst_paise,
        igst_paise=row.igst_paise,
        tax_paise=row.tax_paise,
    )


def _stock_valuation_row_out(row: reports.StockValuationRow) -> StockValuationRowOut:
    return StockValuationRowOut(
        batch_id=row.batch_id,
        product_id=row.product_id,
        product_name=row.product_name,
        batch_no=row.batch_no,
        expiry_date=row.expiry_date,
        qty_on_hand=row.qty_on_hand,
        purchase_rate_paise=row.purchase_rate_paise,
        value_paise=row.value_paise,
        is_quarantined=row.is_quarantined,
        is_expired=row.is_expired,
    )


@router.get("/sales-summary", response_model=SalesSummaryOut)
def sales_summary_endpoint(
    _user: CurrentUser,
    session: DbSession,
    from_date: date | None = None,
    to_date: date | None = None,
    user_id: uuid.UUID | None = None,
) -> SalesSummaryOut:
    result = reports.sales_summary(session, from_date=from_date, to_date=to_date, user_id=user_id)
    return SalesSummaryOut(
        from_date=result.from_date,
        to_date=result.to_date,
        user_id=result.user_id,
        invoice_count=result.invoice_count,
        gross_paise=result.gross_paise,
        discount_paise=result.discount_paise,
        taxable_paise=result.taxable_paise,
        tax_paise=result.tax_paise,
        cgst_paise=result.cgst_paise,
        sgst_paise=result.sgst_paise,
        igst_paise=result.igst_paise,
        total_paise=result.total_paise,
        paid_paise=result.paid_paise,
        credit_paise=result.credit_paise,
        return_count=result.return_count,
        return_total_paise=result.return_total_paise,
        return_taxable_paise=result.return_taxable_paise,
        return_tax_paise=result.return_tax_paise,
    )


@router.get("/purchases-summary", response_model=PurchaseSummaryOut)
def purchases_summary_endpoint(
    _user: CurrentUser,
    session: DbSession,
    from_date: date | None = None,
    to_date: date | None = None,
    supplier_id: uuid.UUID | None = None,
) -> PurchaseSummaryOut:
    result = reports.purchase_summary(
        session, from_date=from_date, to_date=to_date, supplier_id=supplier_id
    )
    return PurchaseSummaryOut(
        from_date=result.from_date,
        to_date=result.to_date,
        supplier_id=result.supplier_id,
        invoice_count=result.invoice_count,
        subtotal_paise=result.subtotal_paise,
        tax_paise=result.tax_paise,
        total_paise=result.total_paise,
        return_count=result.return_count,
        return_total_paise=result.return_total_paise,
        net_purchase_paise=result.net_purchase_paise,
    )


@router.get("/gst-summary", response_model=GstSummaryOut)
def gst_summary_endpoint(
    _user: CurrentUser,
    session: DbSession,
    from_date: date | None = None,
    to_date: date | None = None,
) -> GstSummaryOut:
    result = reports.gst_summary(session, from_date=from_date, to_date=to_date)
    return GstSummaryOut(
        from_date=result.from_date,
        to_date=result.to_date,
        output_rows=[_gst_rate_out(row) for row in result.output_rows],
        input_rows=[_gst_rate_out(row) for row in result.input_rows],
        output_tax_paise=result.output_tax_paise,
        input_tax_paise=result.input_tax_paise,
        net_tax_paise=result.net_tax_paise,
    )


@router.get("/profit", response_model=ProfitSummaryOut)
def profit_summary_endpoint(
    _user: CostUser,
    session: DbSession,
    from_date: date | None = None,
    to_date: date | None = None,
) -> ProfitSummaryOut:
    result = reports.profit_summary(session, from_date=from_date, to_date=to_date)
    return ProfitSummaryOut(
        from_date=result.from_date,
        to_date=result.to_date,
        sales_taxable_paise=result.sales_taxable_paise,
        returns_taxable_paise=result.returns_taxable_paise,
        net_revenue_paise=result.net_revenue_paise,
        cost_of_goods_sold_paise=result.cost_of_goods_sold_paise,
        returns_cost_paise=result.returns_cost_paise,
        net_cost_paise=result.net_cost_paise,
        gross_profit_paise=result.gross_profit_paise,
        expenses_paise=result.expenses_paise,
        net_profit_paise=result.net_profit_paise,
    )


@router.get("/stock-valuation", response_model=StockValuationOut)
def stock_valuation_endpoint(
    _user: CostUser,
    session: DbSession,
    as_of: date | None = None,
) -> StockValuationOut:
    result = reports.stock_valuation(session, as_of=as_of)
    return StockValuationOut(
        as_of=result.as_of,
        rows=[_stock_valuation_row_out(row) for row in result.rows],
        total_qty_base=result.total_qty_base,
        total_value_paise=result.total_value_paise,
    )


@router.get("/staff-sales", response_model=list[StaffSalesRowOut])
def staff_sales_endpoint(
    _user: CurrentUser,
    session: DbSession,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[StaffSalesRowOut]:
    rows = reports.staff_sales(session, from_date=from_date, to_date=to_date)
    return [
        StaffSalesRowOut(
            user_id=row.user_id,
            username=row.username,
            invoice_count=row.invoice_count,
            gross_paise=row.gross_paise,
            discount_paise=row.discount_paise,
            taxable_paise=row.taxable_paise,
            tax_paise=row.tax_paise,
            total_paise=row.total_paise,
            credit_paise=row.credit_paise,
        )
        for row in rows
    ]


def _rows_table(
    title: str,
    headers: list[str],
    rows: list[list[str]],
) -> ExportTable:
    return ExportTable(title=title, headers=headers, rows=rows)


def _export_table(
    name: str,
    session: DbSession,
    *,
    from_date: date | None,
    to_date: date | None,
    as_of: date | None,
    user_id: uuid.UUID | None,
    supplier_id: uuid.UUID | None,
) -> ExportTable:
    result: Any
    if name == "sales-summary":
        result = reports.sales_summary(
            session, from_date=from_date, to_date=to_date, user_id=user_id
        )
        rows = [
            ["Finalised invoices", str(result.invoice_count)],
            ["Gross amount (INR)", format_rupees(result.gross_paise)],
            ["Discount (INR)", format_rupees(result.discount_paise)],
            ["Taxable value (INR)", format_rupees(result.taxable_paise)],
            ["Tax (INR)", format_rupees(result.tax_paise)],
            ["CGST (INR)", format_rupees(result.cgst_paise)],
            ["SGST (INR)", format_rupees(result.sgst_paise)],
            ["IGST (INR)", format_rupees(result.igst_paise)],
            ["Total (INR)", format_rupees(result.total_paise)],
            ["Paid (INR)", format_rupees(result.paid_paise)],
            ["Credit (INR)", format_rupees(result.credit_paise)],
            ["Credit notes", str(result.return_count)],
            ["Credit note total (INR)", format_rupees(result.return_total_paise)],
            ["Credit note tax (INR)", format_rupees(result.return_tax_paise)],
        ]
        return _rows_table("Sales summary", ["Metric", "Value"], rows)
    if name == "purchases-summary":
        result = reports.purchase_summary(
            session, from_date=from_date, to_date=to_date, supplier_id=supplier_id
        )
        rows = [
            ["Purchase invoices", str(result.invoice_count)],
            ["Subtotal (INR)", format_rupees(result.subtotal_paise)],
            ["Tax (INR)", format_rupees(result.tax_paise)],
            ["Total (INR)", format_rupees(result.total_paise)],
            ["Purchase returns", str(result.return_count)],
            ["Purchase return total (INR)", format_rupees(result.return_total_paise)],
            ["Net purchases (INR)", format_rupees(result.net_purchase_paise)],
        ]
        return _rows_table("Purchase summary", ["Metric", "Value"], rows)
    if name == "gst-summary":
        result = reports.gst_summary(session, from_date=from_date, to_date=to_date)
        rows = [
            [
                "Output",
                _rate_label(row.rate_basis_points),
                format_rupees(row.taxable_paise),
                format_rupees(row.cgst_paise),
                format_rupees(row.sgst_paise),
                format_rupees(row.igst_paise),
                format_rupees(row.tax_paise),
            ]
            for row in result.output_rows
        ]
        rows.extend(
            [
                "Input",
                _rate_label(row.rate_basis_points),
                format_rupees(row.taxable_paise),
                "",
                "",
                "",
                format_rupees(row.tax_paise),
            ]
            for row in result.input_rows
        )
        rows.append(
            [
                "Net tax payable",
                "",
                "",
                "",
                "",
                "",
                format_rupees(result.net_tax_paise),
            ]
        )
        return _rows_table(
            "GST summary",
            [
                "Section",
                "Rate",
                "Taxable (INR)",
                "CGST (INR)",
                "SGST (INR)",
                "IGST (INR)",
                "Tax (INR)",
            ],
            rows,
        )
    if name == "profit":
        result = reports.profit_summary(session, from_date=from_date, to_date=to_date)
        rows = [
            ["Sales taxable value (INR)", format_rupees(result.sales_taxable_paise)],
            ["Return taxable value (INR)", format_rupees(result.returns_taxable_paise)],
            ["Net revenue (INR)", format_rupees(result.net_revenue_paise)],
            ["Cost of goods sold (INR)", format_rupees(result.cost_of_goods_sold_paise)],
            ["Cost of returns (INR)", format_rupees(result.returns_cost_paise)],
            ["Net cost (INR)", format_rupees(result.net_cost_paise)],
            ["Gross profit (INR)", format_rupees(result.gross_profit_paise)],
            ["Cash expenses (INR)", format_rupees(result.expenses_paise)],
            ["Net profit (INR)", format_rupees(result.net_profit_paise)],
        ]
        return _rows_table("Profit summary", ["Metric", "Value"], rows)
    if name == "stock-valuation":
        result = reports.stock_valuation(session, as_of=as_of)
        rows = [
            [
                row.product_name,
                row.batch_no,
                row.expiry_date.isoformat(),
                str(row.qty_on_hand),
                format_rupees(row.purchase_rate_paise),
                format_rupees(row.value_paise),
                "yes" if row.is_quarantined else "no",
                "yes" if row.is_expired else "no",
            ]
            for row in result.rows
        ]
        rows.append(
            [
                "TOTAL",
                "",
                "",
                str(result.total_qty_base),
                "",
                format_rupees(result.total_value_paise),
                "",
                "",
            ]
        )
        return _rows_table(
            f"Stock valuation as of {result.as_of.isoformat()}",
            [
                "Product",
                "Batch",
                "Expiry",
                "Qty",
                "Cost per unit (INR)",
                "Value (INR)",
                "Quarantined",
                "Expired",
            ],
            rows,
        )
    if name == "staff-sales":
        result_rows = reports.staff_sales(session, from_date=from_date, to_date=to_date)
        rows = [
            [
                row.username,
                str(row.invoice_count),
                format_rupees(row.gross_paise),
                format_rupees(row.discount_paise),
                format_rupees(row.taxable_paise),
                format_rupees(row.tax_paise),
                format_rupees(row.total_paise),
                format_rupees(row.credit_paise),
            ]
            for row in result_rows
        ]
        return _rows_table(
            "Staff sales",
            [
                "User",
                "Invoices",
                "Gross (INR)",
                "Discount (INR)",
                "Taxable (INR)",
                "Tax (INR)",
                "Total (INR)",
                "Credit (INR)",
            ],
            rows,
        )
    raise NotFoundError("Report not found.")


@router.get("/{report_name}/export", response_model=None)
def export_report_endpoint(
    report_name: str,
    user: CurrentUser,
    session: DbSession,
    format: Literal["csv", "xlsx", "pdf"] = "csv",
    from_date: date | None = None,
    to_date: date | None = None,
    as_of: date | None = None,
    user_id: uuid.UUID | None = None,
    supplier_id: uuid.UUID | None = None,
) -> Response:
    """Export one report as CSV, Excel or PDF."""
    if report_name not in REPORT_NAMES:
        raise NotFoundError("Report not found.")
    if report_name in COST_REPORTS and PERM_VIEW_COST_AND_PROFIT not in user.permissions:
        raise PermissionDeniedError("You do not have permission to view cost and profit.")
    table = _export_table(
        report_name,
        session,
        from_date=from_date,
        to_date=to_date,
        as_of=as_of,
        user_id=user_id,
        supplier_id=supplier_id,
    )
    content: bytes
    media_type: str
    if format == "csv":
        content = render_csv(table)
        media_type = "text/csv; charset=utf-8"
    elif format == "xlsx":
        content = render_xlsx(table)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        content = render_pdf(table)
        media_type = "application/pdf"
    stamp = datetime.now(utc_now().tzinfo).strftime("%Y%m%d-%H%M%S")
    file_name = f"{report_name}-{stamp}.{format}"
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )
