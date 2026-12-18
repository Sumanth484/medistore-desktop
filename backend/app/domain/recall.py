"""Batch recall search across stock, purchases and sales."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Batch,
    Product,
    PurchaseInvoice,
    PurchaseInvoiceLine,
    SaleInvoice,
    SaleInvoiceLine,
    Supplier,
)
from app.domain.errors import InvalidInputError


@dataclass(frozen=True)
class RecallPurchaseRow:
    invoice_no: str
    supplier_name: str
    supplier_invoice_no: str
    invoice_date: date
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    quantity_base: int
    free_qty_base: int


@dataclass(frozen=True)
class RecallSaleRow:
    invoice_no: str
    sale_date: date
    product_id: uuid.UUID
    product_name: str
    batch_no: str
    expiry_date: date
    quantity_base: int
    customer_name: str | None
    customer_phone: str | None


@dataclass(frozen=True)
class RecallResult:
    query: str
    batches: list[Batch]
    purchases: list[RecallPurchaseRow]
    sales: list[RecallSaleRow]


def batch_recall(session: Session, batch_no: str) -> RecallResult:
    """Find a batch number in current stock, purchase lines and finalised sales."""
    cleaned = batch_no.strip()
    if not cleaned:
        raise InvalidInputError("Batch number search must not be empty.")
    term = f"%{cleaned.lower()}%"
    batches = list(
        session.scalars(
            select(Batch)
            .where(func.lower(Batch.batch_no).like(term))
            .order_by(Batch.expiry_date, Batch.batch_no, Batch.id)
        ).all()
    )
    product_ids: set[uuid.UUID] = {batch.product_id for batch in batches}
    purchase_stmt = (
        select(
            PurchaseInvoiceLine,
            PurchaseInvoice.invoice_no,
            PurchaseInvoice.supplier_invoice_no,
            PurchaseInvoice.invoice_date,
            Supplier.name,
        )
        .join(PurchaseInvoice, PurchaseInvoiceLine.invoice_id == PurchaseInvoice.id)
        .join(Supplier, PurchaseInvoice.supplier_id == Supplier.id)
        .where(func.lower(PurchaseInvoiceLine.batch_no).like(term))
        .order_by(PurchaseInvoice.invoice_date.desc(), PurchaseInvoice.id.desc())
    )
    purchase_rows = session.execute(purchase_stmt).all()
    product_ids.update(row[0].product_id for row in purchase_rows)
    sale_stmt = (
        select(SaleInvoiceLine, SaleInvoice.invoice_no, SaleInvoice.sale_date, SaleInvoice)
        .join(SaleInvoice, SaleInvoiceLine.invoice_id == SaleInvoice.id)
        .where(
            SaleInvoice.status == "finalised",
            func.lower(SaleInvoiceLine.batch_no).like(term),
        )
        .order_by(SaleInvoice.sale_date.desc(), SaleInvoice.id.desc())
    )
    sale_rows = session.execute(sale_stmt).all()
    product_ids.update(row[0].product_id for row in sale_rows)
    names: dict[uuid.UUID, str] = {}
    if product_ids:
        rows = session.scalars(select(Product).where(Product.id.in_(product_ids))).all()
        names = {row.id: row.name for row in rows}
    purchases: list[RecallPurchaseRow] = []
    for line, invoice_no, supplier_invoice_no, invoice_date, supplier_name in purchase_rows:
        purchases.append(
            RecallPurchaseRow(
                invoice_no=str(invoice_no),
                supplier_name=str(supplier_name),
                supplier_invoice_no=str(supplier_invoice_no),
                invoice_date=invoice_date,
                product_id=line.product_id,
                product_name=names.get(line.product_id, ""),
                batch_no=line.batch_no,
                expiry_date=line.expiry_date,
                quantity_base=line.quantity_base,
                free_qty_base=line.free_qty_base,
            )
        )
    sales: list[RecallSaleRow] = []
    for line, invoice_no, sale_date, invoice in sale_rows:
        sales.append(
            RecallSaleRow(
                invoice_no=str(invoice_no or ""),
                sale_date=sale_date,
                product_id=line.product_id,
                product_name=names.get(line.product_id, ""),
                batch_no=line.batch_no,
                expiry_date=line.expiry_date,
                quantity_base=line.quantity_base,
                customer_name=invoice.customer_name,
                customer_phone=invoice.customer_phone,
            )
        )
    return RecallResult(query=cleaned, batches=batches, purchases=purchases, sales=sales)
