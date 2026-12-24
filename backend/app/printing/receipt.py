"""Receipt layout builder for 80 mm thermal paper.

The builder only reads persisted invoice values. It never recalculates tax or
totals. Amounts stay in integer paise until Decimal formatting.
"""

from __future__ import annotations

import textwrap
from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from app.domain.shop_settings import (
    DrugLicenceSettings,
    GstSettings,
    InvoiceLayoutSettings,
    PrinterSettings,
    ShopProfileSettings,
)
from app.printing.escpos import PrintLine, sanitize_text

if TYPE_CHECKING:
    from app.db.models import SaleInvoice, SaleInvoiceLine, SalePayment

DEFAULT_FOOTER = "Thank you for your visit. Get well soon!"


def format_inr(paise: int) -> str:
    """Format integer paise as an ASCII-safe INR amount without float math."""
    amount = (Decimal(paise) / Decimal(100)).quantize(Decimal("0.01"))
    return f"INR {amount:.2f}"


def wrap_text(text: str, width: int) -> list[str]:
    """Wrap text to width, breaking long words so nothing is clipped."""
    safe_width = max(8, width)
    normalized = " ".join(text.split())
    if not normalized:
        return [""]
    wrapped = textwrap.wrap(
        normalized,
        width=safe_width,
        break_long_words=True,
        break_on_hyphens=False,
    )
    return wrapped or [""]


def _rate_text(rate_basis_points: int) -> str:
    value = (Decimal(rate_basis_points) / Decimal(100)).quantize(Decimal("0.01"))
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return f"{text}%"


def _pair(
    label: str,
    value: str,
    width: int,
    *,
    bold: bool = False,
    double_height: bool = False,
) -> list[PrintLine]:
    gap = width - len(label) - len(value)
    if gap >= 1:
        return [
            PrintLine(
                text=label + (" " * gap) + value,
                align="left",
                bold=bold,
                double_height=double_height,
            )
        ]
    rows = [PrintLine(text=part) for part in wrap_text(label, width)]
    rows.append(PrintLine(text=value, align="right", bold=bold, double_height=double_height))
    return rows


def _indented(text: str, width: int, indent: str = "  ") -> list[PrintLine]:
    return [PrintLine(text=indent + part) for part in wrap_text(text, max(8, width - len(indent)))]


def _local_time(value: datetime) -> str:
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value
    return aware.astimezone().strftime("%H:%M")


def build_receipt(
    *,
    invoice: SaleInvoice,
    lines: list[SaleInvoiceLine],
    payments: list[SalePayment],
    shop: ShopProfileSettings,
    gst: GstSettings,
    licences: DrugLicenceSettings,
    layout: InvoiceLayoutSettings,
    printer: PrinterSettings,
) -> list[PrintLine]:
    """Build the receipt rows for one persisted finalised invoice."""
    width = max(24, min(64, printer.chars_per_line))

    def clean(value: str | None) -> str:
        return sanitize_text((value or "").strip(), printer.code_page)

    def center(text: str, *, bold: bool = False, double_height: bool = False) -> list[PrintLine]:
        return [
            PrintLine(text=part, align="center", bold=bold, double_height=double_height)
            for part in wrap_text(clean(text), width)
        ]

    rows: list[PrintLine] = []
    separator = PrintLine(text="-" * width)

    # Shop header
    shop_name = clean(shop.shop_name) or "Medical Store"
    rows.extend(center(shop_name, bold=True, double_height=True))
    address_parts = [
        clean(shop.address_line1),
        clean(shop.address_line2),
        " ".join(
            part for part in (clean(shop.city), clean(shop.state), clean(shop.pincode)) if part
        ),
    ]
    for part in address_parts:
        if part:
            rows.extend(center(part))
    if clean(shop.phone):
        rows.extend(center(f"Phone: {clean(shop.phone)}"))
    if clean(shop.email):
        rows.extend(center(clean(shop.email)))
    if layout.show_gstin and clean(gst.gstin):
        rows.extend(center(f"GSTIN: {clean(gst.gstin)}"))
    if layout.show_drug_licences:
        if clean(licences.retail_licence_number):
            rows.extend(center(f"Drug Licence: {clean(licences.retail_licence_number)}"))
        if clean(licences.wholesale_licence_number):
            rows.extend(center(f"Wholesale Licence: {clean(licences.wholesale_licence_number)}"))
    if clean(layout.header_note):
        rows.extend(center(clean(layout.header_note)))

    rows.append(separator)
    rows.extend(center("TAX INVOICE", bold=True))
    rows.extend(_pair("Bill No:", clean(invoice.invoice_no) or "-", width))
    rows.extend(_pair("Date:", invoice.sale_date.strftime("%d/%m/%Y"), width))
    if invoice.finalised_at is not None:
        rows.extend(_pair("Time:", _local_time(invoice.finalised_at), width))
    rows.append(separator)

    # Customer and prescription details
    customer_name = clean(invoice.customer_name) or "Walk-in customer"
    customer_lines = wrap_text(f"Customer: {customer_name}", width)
    rows.extend(PrintLine(text=part) for part in customer_lines)
    if clean(invoice.customer_phone):
        rows.extend(
            PrintLine(text=part)
            for part in wrap_text(f"Phone: {clean(invoice.customer_phone)}", width)
        )
    if clean(invoice.customer_state):
        rows.extend(
            PrintLine(text=part)
            for part in wrap_text(f"State: {clean(invoice.customer_state)}", width)
        )
    if layout.show_prescriber:
        if clean(invoice.prescriber_name):
            prescriber = clean(invoice.prescriber_name)
            reg_no = clean(invoice.prescriber_reg_no)
            label = f"Prescriber: {prescriber}" + (f" ({reg_no})" if reg_no else "")
            rows.extend(PrintLine(text=part) for part in wrap_text(label, width))
        if clean(invoice.prescription_ref):
            rows.extend(
                PrintLine(text=part)
                for part in wrap_text(f"Prescription ref: {clean(invoice.prescription_ref)}", width)
            )
    rows.append(separator)

    # Medicine lines
    for position, line in enumerate(lines, start=1):
        name_parts = wrap_text(f"{position}. {clean(line.product_name)}", width)
        rows.extend(PrintLine(text=part, bold=True) for part in name_parts)

        meta: list[str] = []
        if layout.show_batch_expiry:
            meta.append(f"Batch: {clean(line.batch_no)}")
            meta.append(f"Exp: {line.expiry_date.strftime('%m/%y')}")
        if meta:
            rows.extend(_indented(" ".join(meta), width))
        tax_meta: list[str] = []
        if clean(line.hsn_code):
            tax_meta.append(f"HSN: {clean(line.hsn_code)}")
        if line.gst_rate_basis_points:
            tax_meta.append(f"GST: {_rate_text(line.gst_rate_basis_points)}")
        if tax_meta:
            rows.extend(_indented(" ".join(tax_meta), width))

        rows.extend(
            _indented(
                f"Qty: {line.quantity_base}  Rate: {format_inr(line.unit_price_paise)}",
                width,
            )
        )
        if line.discount_paise > 0:
            rows.extend(_indented(f"Discount: {format_inr(line.discount_paise)}", width))
        rows.extend(_indented(f"Line total: {format_inr(line.total_paise)}", width))

    rows.append(separator)

    # Totals from persisted invoice values
    rows.extend(_pair("Items total:", format_inr(invoice.gross_paise), width))
    if invoice.discount_paise > 0:
        rows.extend(_pair("Discount:", f"- {format_inr(invoice.discount_paise)}", width))
    if invoice.tax_paise > 0:
        rows.extend(_pair("Taxable value:", format_inr(invoice.taxable_paise), width))
        if invoice.igst_paise > 0:
            rows.extend(_pair("IGST (incl.):", format_inr(invoice.igst_paise), width))
        else:
            if invoice.cgst_paise > 0:
                rows.extend(_pair("CGST (incl.):", format_inr(invoice.cgst_paise), width))
            if invoice.sgst_paise > 0:
                rows.extend(_pair("SGST (incl.):", format_inr(invoice.sgst_paise), width))
    rows.append(separator)
    rows.extend(
        _pair("TOTAL:", format_inr(invoice.total_paise), width, bold=True, double_height=True)
    )

    payment_rows = payments or []
    if payment_rows:
        for payment in payment_rows:
            rows.extend(
                _pair(
                    f"Paid ({clean(payment.mode).upper()}):",
                    format_inr(payment.amount_paise),
                    width,
                )
            )
    elif invoice.paid_paise > 0:
        rows.extend(_pair("Paid:", format_inr(invoice.paid_paise), width))

    balance = invoice.total_paise - invoice.paid_paise
    if balance > 0:
        rows.extend(_pair("Balance (credit):", format_inr(balance), width, bold=True))

    if clean(invoice.supervisor_username):
        rows.extend(
            PrintLine(text=part)
            for part in wrap_text(f"Pharmacist: {clean(invoice.supervisor_username)}", width)
        )

    rows.append(separator)
    footer = clean(layout.footer_note) or DEFAULT_FOOTER
    rows.extend(center(footer))
    rows.extend(center("Keep this bill for returns and exchanges."))
    return rows


def build_test_receipt(*, printer_name: str, width: int, now: datetime) -> list[PrintLine]:
    """Build a short controlled test receipt for the selected printer."""
    safe_width = max(24, min(64, width))
    rows: list[PrintLine] = [
        PrintLine(text="MEDISTORE TEST RECEIPT", align="center", bold=True, double_height=True),
        PrintLine(text="-" * safe_width),
    ]
    for part in wrap_text(f"Printer: {printer_name}", safe_width):
        rows.append(PrintLine(text=part))
    rows.append(PrintLine(text=f"Characters per line: {safe_width}"))
    rows.append(PrintLine(text=f"Date: {now.astimezone().strftime('%d/%m/%Y %H:%M')}"))
    rows.append(PrintLine(text="-" * safe_width))
    for part in wrap_text(
        "If you can read this text clearly, the printer is ready for bills.", safe_width
    ):
        rows.append(PrintLine(text=part, align="center"))
    rows.append(PrintLine(text="-" * safe_width))
    rows.append(PrintLine(text="Medistore", align="center"))
    return rows


def receipt_text(lines: list[PrintLine]) -> str:
    """Join print lines into plain text, for tests and logs without customer data."""
    return "\n".join(line.text for line in lines)
