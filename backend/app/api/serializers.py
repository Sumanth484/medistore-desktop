"""Convert domain objects to API response models."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.billing_schemas import (
    H1RegisterRowOut,
    SaleInvoiceOut,
    SaleLineOut,
    SalePaymentOut,
    SaleReturnLineOut,
    SaleReturnOut,
)
from app.api.catalogue_schemas import (
    DuplicateProductOut,
    ManufacturerOut,
    NumberSeriesOut,
    PackUnitOut,
    ProductOut,
    ProductSaltOut,
    SaltOut,
    TaxRateOut,
)
from app.api.customers_schemas import (
    CustomerAgeingOut,
    CustomerLedgerOut,
    CustomerOut,
    CustomerPaymentOut,
)
from app.api.purchases_schemas import (
    PurchaseInvoiceLineOut,
    PurchaseInvoiceOut,
    PurchaseReturnLineOut,
    PurchaseReturnOut,
    SupplierAgeingOut,
    SupplierOut,
    SupplierPaymentOut,
)
from app.api.schemas import AuditEntryOut, RoleOut, UserInfo, UserOut
from app.api.stock_schemas import BatchOut, LedgerOut
from app.db.models import (
    AuditLog,
    Batch,
    Customer,
    CustomerLedger,
    CustomerPayment,
    Manufacturer,
    NumberSeries,
    PackUnit,
    Product,
    ProductComposition,
    PurchaseInvoice,
    PurchaseInvoiceLine,
    PurchaseReturn,
    PurchaseReturnLine,
    SaleInvoice,
    SaleInvoiceLine,
    SalePayment,
    SaleReturn,
    SaleReturnLine,
    Salt,
    StockLedger,
    Supplier,
    SupplierPayment,
    TaxRate,
    User,
)
from app.domain.auth import AuthContext, RolePermissions, role_name_for
from app.domain.billing import H1RegisterRow
from app.domain.credit import customer_balance
from app.domain.customers import CustomerAgeing
from app.domain.purchases import SupplierAgeing


def user_info(context: AuthContext) -> UserInfo:
    return UserInfo(
        id=context.user_id,
        username=context.username,
        full_name=context.full_name,
        role=context.role_name,
        permissions=sorted(context.permissions),
        must_change_password=context.must_change_password,
    )


def user_out(session: Session, user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=role_name_for(session, user.role_id),
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        failed_login_count=user.failed_login_count,
        locked_until=user.locked_until,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def role_out(item: RolePermissions) -> RoleOut:
    return RoleOut(
        id=item.role.id,
        name=item.role.name,
        description=item.role.description,
        is_system=item.role.is_system,
        permissions=sorted(item.permissions),
    )


def audit_entry_out(entry: AuditLog) -> AuditEntryOut:
    return AuditEntryOut(
        seq=entry.seq,
        id=entry.id,
        created_at=entry.created_at,
        user_id=entry.user_id,
        username=entry.username,
        action=entry.action,
        entity_type=entry.entity_type,
        entity_id=entry.entity_id,
        summary=entry.summary,
        detail=entry.detail,
        prev_hash=entry.prev_hash,
        entry_hash=entry.entry_hash,
    )


def manufacturer_out(manufacturer: Manufacturer) -> ManufacturerOut:
    return ManufacturerOut(
        id=manufacturer.id, name=manufacturer.name, is_active=manufacturer.is_active
    )


def salt_out(salt: Salt) -> SaltOut:
    return SaltOut(id=salt.id, name=salt.name, is_active=salt.is_active)


def pack_unit_out(pack: PackUnit) -> PackUnitOut:
    return PackUnitOut(
        id=pack.id,
        product_id=pack.product_id,
        name=pack.name,
        factor=pack.factor,
        barcode=pack.barcode,
    )


def tax_rate_out(rate: TaxRate) -> TaxRateOut:
    return TaxRateOut(
        id=rate.id,
        name=rate.name,
        rate_basis_points=rate.rate_basis_points,
        effective_from=rate.effective_from,
        effective_to=rate.effective_to,
    )


def number_series_out(series: NumberSeries) -> NumberSeriesOut:
    return NumberSeriesOut(
        id=series.id,
        doc_type=series.doc_type,
        financial_year=series.financial_year,
        prefix=series.prefix,
        next_number=series.next_number,
        width=series.width,
    )


def _manufacturer_names(session: Session, manufacturer_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not manufacturer_ids:
        return {}
    rows = session.scalars(select(Manufacturer).where(Manufacturer.id.in_(manufacturer_ids))).all()
    return {row.id: row.name for row in rows}


def products_out(session: Session, products: list[Product]) -> list[ProductOut]:
    """Build product responses for a list without one query per product."""
    if not products:
        return []
    product_ids = [product.id for product in products]
    salts_by_product: dict[uuid.UUID, list[ProductSaltOut]] = {
        product_id: [] for product_id in product_ids
    }
    composition_rows = session.execute(
        select(ProductComposition, Salt.name)
        .join(Salt, ProductComposition.salt_id == Salt.id)
        .where(ProductComposition.product_id.in_(product_ids))
        .order_by(Salt.name)
    ).all()
    for composition, salt_name in composition_rows:
        salts_by_product[composition.product_id].append(
            ProductSaltOut(
                salt_id=composition.salt_id,
                salt_name=salt_name,
                strength=composition.strength,
            )
        )
    packs_by_product: dict[uuid.UUID, list[PackUnitOut]] = {
        product_id: [] for product_id in product_ids
    }
    packs = session.scalars(
        select(PackUnit)
        .where(PackUnit.product_id.in_(product_ids))
        .order_by(PackUnit.factor.desc(), PackUnit.name)
    ).all()
    for pack in packs:
        packs_by_product[pack.product_id].append(pack_unit_out(pack))
    manufacturer_ids = {
        product.manufacturer_id for product in products if product.manufacturer_id is not None
    }
    names = _manufacturer_names(session, manufacturer_ids)
    return [
        ProductOut(
            id=product.id,
            name=product.name,
            product_type=product.product_type,
            manufacturer_id=product.manufacturer_id,
            manufacturer_name=(
                names.get(product.manufacturer_id) if product.manufacturer_id is not None else None
            ),
            base_unit=product.base_unit,
            hsn_code=product.hsn_code,
            schedule=product.schedule,
            gst_rate_basis_points=product.gst_rate_basis_points,
            is_active=product.is_active,
            salts=salts_by_product[product.id],
            pack_units=packs_by_product[product.id],
        )
        for product in products
    ]


def product_out(session: Session, product: Product) -> ProductOut:
    return products_out(session, [product])[0]


def _product_names(session: Session, product_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not product_ids:
        return {}
    rows = session.scalars(select(Product).where(Product.id.in_(product_ids))).all()
    return {row.id: row.name for row in rows}


def batches_out(session: Session, batches: list[Batch]) -> list[BatchOut]:
    names = _product_names(session, {batch.product_id for batch in batches})
    return [
        BatchOut(
            id=batch.id,
            product_id=batch.product_id,
            product_name=names.get(batch.product_id, ""),
            batch_no=batch.batch_no,
            expiry_date=batch.expiry_date,
            mrp_paise=batch.mrp_paise,
            purchase_rate_paise=batch.purchase_rate_paise,
            qty_on_hand=batch.qty_on_hand,
        )
        for batch in batches
    ]


def batch_out(session: Session, batch: Batch) -> BatchOut:
    return batches_out(session, [batch])[0]


def ledger_entries_out(session: Session, entries: list[StockLedger]) -> list[LedgerOut]:
    names = _product_names(session, {entry.product_id for entry in entries})
    batch_ids = {entry.batch_id for entry in entries}
    batch_numbers: dict[uuid.UUID, str] = {}
    if batch_ids:
        rows = session.scalars(select(Batch).where(Batch.id.in_(batch_ids))).all()
        batch_numbers = {row.id: row.batch_no for row in rows}
    return [
        LedgerOut(
            id=entry.id,
            product_id=entry.product_id,
            product_name=names.get(entry.product_id, ""),
            batch_id=entry.batch_id,
            batch_no=batch_numbers.get(entry.batch_id, ""),
            movement_type=entry.movement_type,
            quantity_delta=entry.quantity_delta,
            balance_after=entry.balance_after,
            reference_type=entry.reference_type,
            reference_id=entry.reference_id,
            reason=entry.reason,
            created_by=entry.created_by,
            created_at=entry.created_at,
        )
        for entry in entries
    ]


def ledger_entry_out(session: Session, entry: StockLedger) -> LedgerOut:
    return ledger_entries_out(session, [entry])[0]


def supplier_out(session: Session, supplier: Supplier) -> SupplierOut:
    return suppliers_out(session, [supplier])[0]


def suppliers_out(session: Session, suppliers: list[Supplier]) -> list[SupplierOut]:
    from app.domain.purchases import supplier_balance

    return [
        SupplierOut(
            id=supplier.id,
            name=supplier.name,
            phone=supplier.phone,
            gstin=supplier.gstin,
            address=supplier.address,
            is_active=supplier.is_active,
            balance_paise=supplier_balance(session, supplier.id),
        )
        for supplier in suppliers
    ]


def supplier_payment_out(payment: SupplierPayment) -> SupplierPaymentOut:
    return SupplierPaymentOut(
        id=payment.id,
        supplier_id=payment.supplier_id,
        amount_paise=payment.amount_paise,
        paid_on=payment.paid_on,
        mode=payment.mode,
        reference=payment.reference,
        note=payment.note,
    )


def purchase_invoices_out(
    session: Session, invoices: list[PurchaseInvoice]
) -> list[PurchaseInvoiceOut]:
    if not invoices:
        return []
    invoice_ids = [invoice.id for invoice in invoices]
    line_rows = session.scalars(
        select(PurchaseInvoiceLine)
        .where(PurchaseInvoiceLine.invoice_id.in_(invoice_ids))
        .order_by(PurchaseInvoiceLine.id)
    ).all()
    product_names = _product_names(session, {row.product_id for row in line_rows})
    lines_by_invoice: dict[uuid.UUID, list[PurchaseInvoiceLineOut]] = {
        invoice_id: [] for invoice_id in invoice_ids
    }
    for row in line_rows:
        lines_by_invoice[row.invoice_id].append(
            PurchaseInvoiceLineOut(
                id=row.id,
                product_id=row.product_id,
                product_name=product_names.get(row.product_id, ""),
                batch_id=row.batch_id,
                batch_no=row.batch_no,
                expiry_date=row.expiry_date,
                quantity_base=row.quantity_base,
                free_qty_base=row.free_qty_base,
                purchase_rate_paise=row.purchase_rate_paise,
                gst_rate_basis_points=row.gst_rate_basis_points,
                line_total_paise=row.line_total_paise,
                tax_amount_paise=row.tax_amount_paise,
                total_paise=row.total_paise,
                effective_cost_paise=row.effective_cost_paise,
            )
        )
    supplier_ids = {invoice.supplier_id for invoice in invoices}
    supplier_names: dict[uuid.UUID, str] = {}
    if supplier_ids:
        supplier_rows = session.scalars(select(Supplier).where(Supplier.id.in_(supplier_ids))).all()
        supplier_names = {row.id: row.name for row in supplier_rows}
    return [
        PurchaseInvoiceOut(
            id=invoice.id,
            invoice_no=invoice.invoice_no,
            supplier_id=invoice.supplier_id,
            supplier_name=supplier_names.get(invoice.supplier_id, ""),
            supplier_invoice_no=invoice.supplier_invoice_no,
            invoice_date=invoice.invoice_date,
            subtotal_paise=invoice.subtotal_paise,
            tax_paise=invoice.tax_paise,
            total_paise=invoice.total_paise,
            lines=lines_by_invoice[invoice.id],
        )
        for invoice in invoices
    ]


def purchase_invoice_out(session: Session, invoice: PurchaseInvoice) -> PurchaseInvoiceOut:
    return purchase_invoices_out(session, [invoice])[0]


def purchase_returns_out(
    session: Session, returns: list[PurchaseReturn]
) -> list[PurchaseReturnOut]:
    if not returns:
        return []
    return_ids = [item.id for item in returns]
    line_rows = session.scalars(
        select(PurchaseReturnLine)
        .where(PurchaseReturnLine.return_id.in_(return_ids))
        .order_by(PurchaseReturnLine.id)
    ).all()
    product_names = _product_names(session, {row.product_id for row in line_rows})
    lines_by_return: dict[uuid.UUID, list[PurchaseReturnLineOut]] = {
        return_id: [] for return_id in return_ids
    }
    for row in line_rows:
        lines_by_return[row.return_id].append(
            PurchaseReturnLineOut(
                id=row.id,
                invoice_line_id=row.invoice_line_id,
                product_id=row.product_id,
                product_name=product_names.get(row.product_id, ""),
                batch_id=row.batch_id,
                quantity_base=row.quantity_base,
                line_total_paise=row.line_total_paise,
                tax_amount_paise=row.tax_amount_paise,
                total_paise=row.total_paise,
            )
        )
    supplier_ids = {item.supplier_id for item in returns}
    supplier_names: dict[uuid.UUID, str] = {}
    if supplier_ids:
        supplier_rows = session.scalars(select(Supplier).where(Supplier.id.in_(supplier_ids))).all()
        supplier_names = {row.id: row.name for row in supplier_rows}
    return [
        PurchaseReturnOut(
            id=item.id,
            debit_note_no=item.debit_note_no,
            supplier_id=item.supplier_id,
            supplier_name=supplier_names.get(item.supplier_id, ""),
            invoice_id=item.invoice_id,
            return_date=item.return_date,
            total_paise=item.total_paise,
            reason=item.reason,
            lines=lines_by_return[item.id],
        )
        for item in returns
    ]


def purchase_return_out(session: Session, item: PurchaseReturn) -> PurchaseReturnOut:
    return purchase_returns_out(session, [item])[0]


def supplier_ageing_out(item: SupplierAgeing, *, as_of: date) -> SupplierAgeingOut:
    return SupplierAgeingOut(
        supplier_id=item.supplier_id,
        supplier_name=item.supplier_name,
        outstanding_paise=item.outstanding_paise,
        current_paise=item.current_paise,
        days_31_60_paise=item.days_31_60_paise,
        days_61_90_paise=item.days_61_90_paise,
        over_90_paise=item.over_90_paise,
        as_of=as_of,
    )


def sale_invoices_out(session: Session, invoices: list[SaleInvoice]) -> list[SaleInvoiceOut]:
    if not invoices:
        return []
    invoice_ids = [invoice.id for invoice in invoices]
    line_rows = session.scalars(
        select(SaleInvoiceLine)
        .where(SaleInvoiceLine.invoice_id.in_(invoice_ids))
        .order_by(SaleInvoiceLine.position, SaleInvoiceLine.id)
    ).all()
    lines_by_invoice: dict[uuid.UUID, list[SaleLineOut]] = {
        invoice_id: [] for invoice_id in invoice_ids
    }
    for row in line_rows:
        lines_by_invoice[row.invoice_id].append(
            SaleLineOut(
                id=row.id,
                product_id=row.product_id,
                product_name=row.product_name,
                batch_id=row.batch_id,
                batch_no=row.batch_no,
                expiry_date=row.expiry_date,
                schedule=row.schedule,
                hsn_code=row.hsn_code,
                quantity_base=row.quantity_base,
                mrp_paise=row.mrp_paise,
                unit_price_paise=row.unit_price_paise,
                discount_paise=row.discount_paise,
                gst_rate_basis_points=row.gst_rate_basis_points,
                gross_paise=row.gross_paise,
                taxable_paise=row.taxable_paise,
                tax_paise=row.tax_paise,
                cgst_paise=row.cgst_paise,
                sgst_paise=row.sgst_paise,
                igst_paise=row.igst_paise,
                total_paise=row.total_paise,
                batch_override_reason=row.batch_override_reason,
            )
        )
        payment_rows = session.scalars(
            select(SalePayment)
            .where(SalePayment.invoice_id.in_(invoice_ids))
            .order_by(SalePayment.position, SalePayment.id)
        ).all()
    payments_by_invoice: dict[uuid.UUID, list[SalePaymentOut]] = {
        invoice_id: [] for invoice_id in invoice_ids
    }
    for payment in payment_rows:
        payments_by_invoice[payment.invoice_id].append(
            SalePaymentOut(
                id=payment.id,
                mode=payment.mode,
                amount_paise=payment.amount_paise,
                reference=payment.reference,
            )
        )
    return [
        SaleInvoiceOut(
            id=invoice.id,
            invoice_no=invoice.invoice_no,
            financial_year=invoice.financial_year,
            status=invoice.status,
            request_key=invoice.request_key,
            customer_id=invoice.customer_id,
            sale_date=invoice.sale_date,
            customer_name=invoice.customer_name,
            customer_phone=invoice.customer_phone,
            customer_state=invoice.customer_state,
            prescriber_name=invoice.prescriber_name,
            prescriber_reg_no=invoice.prescriber_reg_no,
            prescription_ref=invoice.prescription_ref,
            inter_state=invoice.inter_state,
            gross_paise=invoice.gross_paise,
            discount_paise=invoice.discount_paise,
            taxable_paise=invoice.taxable_paise,
            tax_paise=invoice.tax_paise,
            cgst_paise=invoice.cgst_paise,
            sgst_paise=invoice.sgst_paise,
            igst_paise=invoice.igst_paise,
            total_paise=invoice.total_paise,
            paid_paise=invoice.paid_paise,
            supervisor_username=invoice.supervisor_username,
            finalised_at=invoice.finalised_at,
            lines=lines_by_invoice[invoice.id],
            payments=payments_by_invoice[invoice.id],
        )
        for invoice in invoices
    ]


def sale_invoice_out(session: Session, invoice: SaleInvoice) -> SaleInvoiceOut:
    return sale_invoices_out(session, [invoice])[0]


def customers_out(session: Session, customers: list[Customer]) -> list[CustomerOut]:
    rows: list[CustomerOut] = []
    for customer in customers:
        balance = customer_balance(session, customer.id)
        rows.append(
            CustomerOut(
                id=customer.id,
                name=customer.name,
                phone=customer.phone,
                credit_limit_paise=customer.credit_limit_paise,
                balance_paise=balance,
                available_credit_paise=max(customer.credit_limit_paise - balance, 0),
                is_active=customer.is_active,
            )
        )
    return rows


def customer_out(session: Session, customer: Customer) -> CustomerOut:
    return customers_out(session, [customer])[0]


def customer_payment_out(payment: CustomerPayment) -> CustomerPaymentOut:
    return CustomerPaymentOut(
        id=payment.id,
        customer_id=payment.customer_id,
        amount_paise=payment.amount_paise,
        received_on=payment.received_on,
        mode=payment.mode,
        reference=payment.reference,
        note=payment.note,
    )


def customer_ledger_entries_out(entries: list[CustomerLedger]) -> list[CustomerLedgerOut]:
    return [
        CustomerLedgerOut(
            id=entry.id,
            customer_id=entry.customer_id,
            entry_type=entry.entry_type,
            entry_date=entry.entry_date,
            amount_paise=entry.amount_paise,
            balance_after=entry.balance_after,
            reference_type=entry.reference_type,
            reference_id=entry.reference_id,
            note=entry.note,
            created_by=entry.created_by,
            created_at=entry.created_at,
        )
        for entry in entries
    ]


def customer_ageing_out(item: CustomerAgeing, *, as_of: date) -> CustomerAgeingOut:
    return CustomerAgeingOut(
        customer_id=item.customer_id,
        customer_name=item.customer_name,
        phone=item.phone,
        outstanding_paise=item.outstanding_paise,
        current_paise=item.current_paise,
        days_31_60_paise=item.days_31_60_paise,
        days_61_90_paise=item.days_61_90_paise,
        over_90_paise=item.over_90_paise,
        as_of=as_of,
    )


def sale_returns_out(session: Session, returns: list[SaleReturn]) -> list[SaleReturnOut]:
    if not returns:
        return []
    return_ids = [item.id for item in returns]
    line_rows = session.scalars(
        select(SaleReturnLine)
        .where(SaleReturnLine.return_id.in_(return_ids))
        .order_by(SaleReturnLine.position, SaleReturnLine.id)
    ).all()
    invoice_line_ids = {row.invoice_line_id for row in line_rows}
    invoice_lines: dict[uuid.UUID, SaleInvoiceLine] = {}
    if invoice_line_ids:
        rows = session.scalars(
            select(SaleInvoiceLine).where(SaleInvoiceLine.id.in_(invoice_line_ids))
        ).all()
        invoice_lines = {row.id: row for row in rows}
    lines_by_return: dict[uuid.UUID, list[SaleReturnLineOut]] = {
        return_id: [] for return_id in return_ids
    }
    for row in line_rows:
        source = invoice_lines.get(row.invoice_line_id)
        lines_by_return[row.return_id].append(
            SaleReturnLineOut(
                id=row.id,
                invoice_line_id=row.invoice_line_id,
                product_id=row.product_id,
                product_name=source.product_name if source is not None else "",
                batch_id=row.batch_id,
                batch_no=source.batch_no if source is not None else "",
                quantity_base=row.quantity_base,
                restock=row.restock,
                gst_rate_basis_points=row.gst_rate_basis_points,
                taxable_paise=row.taxable_paise,
                tax_paise=row.tax_paise,
                cgst_paise=row.cgst_paise,
                sgst_paise=row.sgst_paise,
                igst_paise=row.igst_paise,
                total_paise=row.total_paise,
            )
        )
    invoice_ids = {item.invoice_id for item in returns}
    invoice_numbers: dict[uuid.UUID, str] = {}
    if invoice_ids:
        invoice_rows = session.scalars(
            select(SaleInvoice).where(SaleInvoice.id.in_(invoice_ids))
        ).all()
        invoice_numbers = {row.id: row.invoice_no or "" for row in invoice_rows}
    return [
        SaleReturnOut(
            id=item.id,
            credit_note_no=item.credit_note_no,
            financial_year=item.financial_year,
            request_key=item.request_key,
            invoice_id=item.invoice_id,
            invoice_no=invoice_numbers.get(item.invoice_id, ""),
            return_date=item.return_date,
            reason=item.reason,
            refund_mode=item.refund_mode,
            refund_reference=item.refund_reference,
            taxable_paise=item.taxable_paise,
            tax_paise=item.tax_paise,
            cgst_paise=item.cgst_paise,
            sgst_paise=item.sgst_paise,
            igst_paise=item.igst_paise,
            total_paise=item.total_paise,
            lines=lines_by_return[item.id],
        )
        for item in returns
    ]


def sale_return_out(session: Session, item: SaleReturn) -> SaleReturnOut:
    return sale_returns_out(session, [item])[0]


def h1_register_rows_out(rows: list[H1RegisterRow]) -> list[H1RegisterRowOut]:
    return [
        H1RegisterRowOut(
            invoice_id=row.invoice_id,
            invoice_no=row.invoice_no,
            sale_date=row.sale_date,
            product_name=row.product_name,
            batch_no=row.batch_no,
            expiry_date=row.expiry_date,
            quantity_base=row.quantity_base,
            patient_name=row.patient_name,
            prescriber_name=row.prescriber_name,
            prescriber_reg_no=row.prescriber_reg_no,
        )
        for row in rows
    ]


def duplicate_products_out(session: Session, products: list[Product]) -> list[DuplicateProductOut]:
    manufacturer_ids = {
        product.manufacturer_id for product in products if product.manufacturer_id is not None
    }
    names = _manufacturer_names(session, manufacturer_ids)
    return [
        DuplicateProductOut(
            id=product.id,
            name=product.name,
            manufacturer_name=(
                names.get(product.manufacturer_id) if product.manufacturer_id is not None else None
            ),
            is_active=product.is_active,
        )
        for product in products
    ]
