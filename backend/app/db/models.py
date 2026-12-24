"""ORM models for users, roles, permissions and sessions."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.common.clock import utc_now
from app.common.ids import new_uuid7
from app.db.base import Base
from app.db.types import UTCDateTime


class Role(Base):
    __tablename__ = "role"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    name: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class Permission(Base):
    __tablename__ = "permission"

    code: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False, default="")


class RolePermission(Base):
    __tablename__ = "role_permission"

    role_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("role.id", ondelete="CASCADE"), primary_key=True
    )
    permission_code: Mapped[str] = mapped_column(
        String(60), ForeignKey("permission.code", ondelete="CASCADE"), primary_key=True
    )


class User(Base):
    __tablename__ = "user"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    username: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("role.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    failed_login_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class UserSession(Base):
    __tablename__ = "user_session"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_log"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, default=new_uuid7, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True, index=True
    )
    username: Mapped[str | None] = mapped_column(String(50), nullable=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)


class Setting(Base):
    __tablename__ = "setting"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )


class Manufacturer(Base):
    __tablename__ = "manufacturer"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class Salt(Base):
    __tablename__ = "salt"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class TaxRate(Base):
    __tablename__ = "tax_rate"
    __table_args__ = (
        CheckConstraint("rate_basis_points >= 0 AND rate_basis_points <= 10000", name="rate_range"),
        UniqueConstraint(
            "rate_basis_points",
            "effective_from",
            name="uq_tax_rate_rate_effective_from",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    rate_basis_points: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class Product(Base):
    __tablename__ = "product"
    __table_args__ = (
        CheckConstraint(
            "gst_rate_basis_points >= 0 AND gst_rate_basis_points <= 10000",
            name="gst_rate_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    product_type: Mapped[str] = mapped_column(String(20), nullable=False, default="medicine")
    manufacturer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("manufacturer.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    base_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    hsn_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    schedule: Mapped[str | None] = mapped_column(String(4), nullable=True)
    gst_rate_basis_points: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class ProductComposition(Base):
    __tablename__ = "product_composition"

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("product.id", ondelete="CASCADE"), primary_key=True
    )
    salt_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("salt.id", ondelete="RESTRICT"), primary_key=True
    )
    strength: Mapped[str] = mapped_column(String(40), nullable=False)


class PackUnit(Base):
    __tablename__ = "pack_unit"
    __table_args__ = (CheckConstraint("factor > 0", name="factor_positive"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("product.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(30), nullable=False)
    factor: Mapped[int] = mapped_column(Integer, nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class Batch(Base):
    __tablename__ = "batch"
    __table_args__ = (
        CheckConstraint("mrp_paise > 0", name="mrp_positive"),
        CheckConstraint("purchase_rate_paise >= 0", name="purchase_rate_non_negative"),
        CheckConstraint("qty_on_hand >= 0", name="qty_on_hand_non_negative"),
        UniqueConstraint(
            "product_id", "batch_no", "expiry_date", name="uq_batch_product_batch_no_expiry"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("product.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_no: Mapped[str] = mapped_column(String(40), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    mrp_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    purchase_rate_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    qty_on_hand: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rack: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    is_quarantined: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quarantine_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    quarantined_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class StockLedger(Base):
    """Append-only stock movements. Rows are never changed or removed."""

    __tablename__ = "stock_ledger"
    __table_args__ = (
        CheckConstraint("quantity_delta <> 0", name="quantity_delta_non_zero"),
        CheckConstraint("balance_after >= 0", name="balance_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("product.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("batch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    movement_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    reference_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, index=True
    )


class NumberSeries(Base):
    __tablename__ = "number_series"
    __table_args__ = (
        CheckConstraint("next_number >= 1", name="next_number_positive"),
        CheckConstraint("width >= 1 AND width <= 10", name="width_range"),
        UniqueConstraint(
            "doc_type", "financial_year", name="uq_number_series_doc_type_financial_year"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    doc_type: Mapped[str] = mapped_column(String(30), nullable=False)
    financial_year: Mapped[str] = mapped_column(String(7), nullable=False)
    prefix: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    next_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class Supplier(Base):
    __tablename__ = "supplier"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class PurchaseInvoice(Base):
    __tablename__ = "purchase_invoice"
    __table_args__ = (
        CheckConstraint("subtotal_paise >= 0", name="subtotal_non_negative"),
        CheckConstraint("tax_paise >= 0", name="tax_non_negative"),
        CheckConstraint("total_paise >= 0", name="total_non_negative"),
        UniqueConstraint(
            "supplier_id", "supplier_invoice_no", name="uq_purchase_invoice_supplier_invoice"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    invoice_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("supplier.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    supplier_invoice_no: Mapped[str] = mapped_column(String(60), nullable=False)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    subtotal_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class PurchaseInvoiceLine(Base):
    __tablename__ = "purchase_invoice_line"
    __table_args__ = (
        CheckConstraint("quantity_base > 0", name="quantity_positive"),
        CheckConstraint("free_qty_base >= 0", name="free_qty_non_negative"),
        CheckConstraint("purchase_rate_paise >= 0", name="rate_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("purchase_invoice.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("product.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("batch.id", ondelete="RESTRICT"), nullable=False
    )
    batch_no: Mapped[str] = mapped_column(String(40), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity_base: Mapped[int] = mapped_column(Integer, nullable=False)
    free_qty_base: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    purchase_rate_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    gst_rate_basis_points: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_cost_paise: Mapped[int] = mapped_column(Integer, nullable=False)


class SupplierPayment(Base):
    __tablename__ = "supplier_payment"
    __table_args__ = (CheckConstraint("amount_paise > 0", name="amount_positive"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("supplier.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    paid_on: Mapped[date] = mapped_column(Date, nullable=False)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class PurchaseReturn(Base):
    __tablename__ = "purchase_return"
    __table_args__ = (CheckConstraint("total_paise >= 0", name="total_non_negative"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    debit_note_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("supplier.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("purchase_invoice.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    return_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class PurchaseReturnLine(Base):
    __tablename__ = "purchase_return_line"
    __table_args__ = (CheckConstraint("quantity_base > 0", name="quantity_positive"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    return_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("purchase_return.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_line_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("purchase_invoice_line.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("product.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("batch.id", ondelete="RESTRICT"), nullable=False
    )
    quantity_base: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)


class SaleInvoice(Base):
    __tablename__ = "sale_invoice"
    __table_args__ = (
        CheckConstraint("gross_paise >= 0", name="gross_non_negative"),
        CheckConstraint("discount_paise >= 0", name="discount_non_negative"),
        CheckConstraint("taxable_paise >= 0", name="taxable_non_negative"),
        CheckConstraint("tax_paise >= 0", name="tax_non_negative"),
        CheckConstraint("cgst_paise >= 0", name="cgst_non_negative"),
        CheckConstraint("sgst_paise >= 0", name="sgst_non_negative"),
        CheckConstraint("igst_paise >= 0", name="igst_non_negative"),
        CheckConstraint("total_paise >= 0", name="total_non_negative"),
        CheckConstraint("status IN ('held', 'finalised')", name="status_valid"),
        UniqueConstraint("financial_year", "invoice_no", name="uq_sale_invoice_fy_invoice_no"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    invoice_no: Mapped[str | None] = mapped_column(String(40), nullable=True)
    financial_year: Mapped[str | None] = mapped_column(String(7), nullable=True)
    request_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="held")
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    sale_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    customer_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    customer_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    customer_state: Mapped[str | None] = mapped_column(String(80), nullable=True)
    prescriber_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prescriber_reg_no: Mapped[str | None] = mapped_column(String(60), nullable=True)
    prescription_ref: Mapped[str | None] = mapped_column(String(60), nullable=True)
    inter_state: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    gross_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discount_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    taxable_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tax_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cgst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sgst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    igst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    paid_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    supervisor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    supervisor_username: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    finalised_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    finalised_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class SaleInvoiceLine(Base):
    __tablename__ = "sale_invoice_line"
    __table_args__ = (
        CheckConstraint("quantity_base > 0", name="quantity_positive"),
        CheckConstraint("mrp_paise > 0", name="mrp_positive"),
        CheckConstraint("unit_price_paise >= 0", name="unit_price_non_negative"),
        CheckConstraint("discount_paise >= 0", name="discount_non_negative"),
        CheckConstraint("discount_paise <= gross_paise", name="discount_within_gross"),
        CheckConstraint(
            "gst_rate_basis_points >= 0 AND gst_rate_basis_points <= 10000",
            name="gst_rate_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sale_invoice.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("product.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("batch.id", ondelete="RESTRICT"), nullable=False
    )
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    batch_no: Mapped[str] = mapped_column(String(40), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    schedule: Mapped[str | None] = mapped_column(String(4), nullable=True)
    hsn_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    quantity_base: Mapped[int] = mapped_column(Integer, nullable=False)
    mrp_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gst_rate_basis_points: Mapped[int] = mapped_column(Integer, nullable=False)
    gross_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    taxable_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    cgst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sgst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    igst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    batch_override_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class SalePayment(Base):
    __tablename__ = "sale_payment"
    __table_args__ = (CheckConstraint("amount_paise > 0", name="amount_positive"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sale_invoice.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class PrintJob(Base):
    """One receipt submission attempt to the Windows print spooler."""

    __tablename__ = "print_job"
    __table_args__ = (
        CheckConstraint("status IN ('submitted', 'failed')", name="status_valid"),
        CheckConstraint("attempt >= 1", name="attempt_positive"),
        CheckConstraint("copies >= 1", name="copies_positive"),
        UniqueConstraint("request_key", name="uq_print_job_request_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("sale_invoice.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    windows_job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    copies: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    error_message: Mapped[str | None] = mapped_column(String(300), nullable=True)
    request_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, index=True
    )


class StockCount(Base):
    """Physical stock count for one rack, from draft to review to reconciliation."""

    __tablename__ = "stock_count"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'reviewed', 'reconciled')", name="status_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    rack: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="draft")
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    counted_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    counted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    reconciled_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    reconciled_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class StockCountLine(Base):
    __tablename__ = "stock_count_line"
    __table_args__ = (
        CheckConstraint("system_qty_base >= 0", name="system_qty_non_negative"),
        CheckConstraint(
            "counted_qty_base IS NULL OR counted_qty_base >= 0",
            name="counted_qty_non_negative",
        ),
        UniqueConstraint("count_id", "batch_id", name="uq_stock_count_line_count_batch"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    count_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("stock_count.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("batch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("product.id", ondelete="RESTRICT"), nullable=False
    )
    system_qty_base: Mapped[int] = mapped_column(Integer, nullable=False)
    counted_qty_base: Mapped[int | None] = mapped_column(Integer, nullable=True)
    difference_qty_base: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CashShift(Base):
    """Counter cash shift from opening float to counted close."""

    __tablename__ = "cash_shift"
    __table_args__ = (
        CheckConstraint("opening_float_paise >= 0", name="opening_float_non_negative"),
        CheckConstraint(
            "counted_cash_paise IS NULL OR counted_cash_paise >= 0",
            name="counted_non_negative",
        ),
        CheckConstraint("status IN ('open', 'closed')", name="status_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    counter_name: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="open", index=True)
    opening_float_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    opened_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    opened_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, index=True
    )
    closed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    expected_cash_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    counted_cash_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    difference_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    closing_note: Mapped[str | None] = mapped_column(String(200), nullable=True)


class CashMovement(Base):
    """Cash paid out of the drawer during a shift: an expense or a withdrawal."""

    __tablename__ = "cash_movement"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="amount_positive"),
        CheckConstraint("movement_type IN ('expense', 'withdrawal')", name="movement_type_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    shift_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("cash_shift.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    movement_type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    happened_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class Customer(Base):
    """Customer master: name and phone only, plus a credit limit."""

    __tablename__ = "customer"
    __table_args__ = (CheckConstraint("credit_limit_paise >= 0", name="credit_limit_non_negative"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(30), nullable=False, unique=True, index=True)
    credit_limit_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class CustomerPayment(Base):
    """Money received from a customer against credit dues."""

    __tablename__ = "customer_payment"
    __table_args__ = (CheckConstraint("amount_paise > 0", name="amount_positive"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("customer.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    received_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class CustomerLedger(Base):
    """Append-only customer credit ledger. Signed amounts: plus adds due, minus reduces."""

    __tablename__ = "customer_ledger"
    __table_args__ = (
        CheckConstraint("amount_paise <> 0", name="amount_non_zero"),
        CheckConstraint("balance_after >= 0", name="balance_non_negative"),
        CheckConstraint("entry_type IN ('sale', 'collection', 'return')", name="entry_type_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("customer.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    entry_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    reference_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, index=True
    )


class SaleReturn(Base):
    """Credit note for goods returned against a finalised sale invoice."""

    __tablename__ = "sale_return"
    __table_args__ = (
        CheckConstraint("taxable_paise >= 0", name="taxable_non_negative"),
        CheckConstraint("tax_paise >= 0", name="tax_non_negative"),
        CheckConstraint("cgst_paise >= 0", name="cgst_non_negative"),
        CheckConstraint("sgst_paise >= 0", name="sgst_non_negative"),
        CheckConstraint("igst_paise >= 0", name="igst_non_negative"),
        CheckConstraint("total_paise >= 0", name="total_non_negative"),
        UniqueConstraint(
            "financial_year", "credit_note_no", name="uq_sale_return_fy_credit_note_no"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    credit_note_no: Mapped[str] = mapped_column(String(40), nullable=False)
    financial_year: Mapped[str] = mapped_column(String(7), nullable=False)
    request_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sale_invoice.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    return_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    refund_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    refund_reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    taxable_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tax_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cgst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sgst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    igst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class SaleReturnLine(Base):
    __tablename__ = "sale_return_line"
    __table_args__ = (
        CheckConstraint("quantity_base > 0", name="quantity_positive"),
        CheckConstraint(
            "gst_rate_basis_points >= 0 AND gst_rate_basis_points <= 10000",
            name="gst_rate_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    return_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sale_return.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    invoice_line_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sale_invoice_line.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("product.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("batch.id", ondelete="RESTRICT"), nullable=False
    )
    quantity_base: Mapped[int] = mapped_column(Integer, nullable=False)
    restock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    gst_rate_basis_points: Mapped[int] = mapped_column(Integer, nullable=False)
    taxable_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tax_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cgst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sgst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    igst_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
