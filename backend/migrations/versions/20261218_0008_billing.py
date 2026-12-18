"""Create billing tables: sale_invoice, sale_invoice_line and sale_payment.

Revision ID: 0008_billing
Revises: 0007_purchases
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_billing"
down_revision: str | None = "0007_purchases"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sale_invoice",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_no", sa.String(length=40), nullable=True),
        sa.Column("financial_year", sa.String(length=7), nullable=True),
        sa.Column("request_key", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("sale_date", sa.Date(), nullable=False),
        sa.Column("customer_name", sa.String(length=120), nullable=True),
        sa.Column("customer_phone", sa.String(length=30), nullable=True),
        sa.Column("customer_state", sa.String(length=80), nullable=True),
        sa.Column("prescriber_name", sa.String(length=120), nullable=True),
        sa.Column("prescriber_reg_no", sa.String(length=60), nullable=True),
        sa.Column("prescription_ref", sa.String(length=60), nullable=True),
        sa.Column("inter_state", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("gross_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("discount_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("taxable_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tax_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cgst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sgst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("igst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("supervisor_user_id", sa.Uuid(), nullable=True),
        sa.Column("supervisor_username", sa.String(length=50), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("finalised_by", sa.Uuid(), nullable=True),
        sa.Column("finalised_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("gross_paise >= 0", name=op.f("ck_sale_invoice_gross_non_negative")),
        sa.CheckConstraint(
            "discount_paise >= 0", name=op.f("ck_sale_invoice_discount_non_negative")
        ),
        sa.CheckConstraint("taxable_paise >= 0", name=op.f("ck_sale_invoice_taxable_non_negative")),
        sa.CheckConstraint("tax_paise >= 0", name=op.f("ck_sale_invoice_tax_non_negative")),
        sa.CheckConstraint("cgst_paise >= 0", name=op.f("ck_sale_invoice_cgst_non_negative")),
        sa.CheckConstraint("sgst_paise >= 0", name=op.f("ck_sale_invoice_sgst_non_negative")),
        sa.CheckConstraint("igst_paise >= 0", name=op.f("ck_sale_invoice_igst_non_negative")),
        sa.CheckConstraint("total_paise >= 0", name=op.f("ck_sale_invoice_total_non_negative")),
        sa.CheckConstraint(
            "status IN ('held', 'finalised')", name=op.f("ck_sale_invoice_status_valid")
        ),
        sa.ForeignKeyConstraint(
            ["supervisor_user_id"],
            ["user.id"],
            name=op.f("fk_sale_invoice_supervisor_user_id_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_sale_invoice_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["finalised_by"],
            ["user.id"],
            name=op.f("fk_sale_invoice_finalised_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_invoice")),
        sa.UniqueConstraint("request_key", name=op.f("uq_sale_invoice_request_key")),
        sa.UniqueConstraint("financial_year", "invoice_no", name="uq_sale_invoice_fy_invoice_no"),
    )
    op.create_index(op.f("ix_sale_invoice_sale_date"), "sale_invoice", ["sale_date"])
    op.create_table(
        "sale_invoice_line",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("batch_no", sa.String(length=40), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("schedule", sa.String(length=4), nullable=True),
        sa.Column("hsn_code", sa.String(length=8), nullable=True),
        sa.Column("quantity_base", sa.Integer(), nullable=False),
        sa.Column("mrp_paise", sa.Integer(), nullable=False),
        sa.Column("unit_price_paise", sa.Integer(), nullable=False),
        sa.Column("discount_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("gst_rate_basis_points", sa.Integer(), nullable=False),
        sa.Column("gross_paise", sa.Integer(), nullable=False),
        sa.Column("taxable_paise", sa.Integer(), nullable=False),
        sa.Column("tax_paise", sa.Integer(), nullable=False),
        sa.Column("cgst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sgst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("igst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_paise", sa.Integer(), nullable=False),
        sa.Column("batch_override_reason", sa.String(length=200), nullable=True),
        sa.CheckConstraint(
            "quantity_base > 0", name=op.f("ck_sale_invoice_line_quantity_positive")
        ),
        sa.CheckConstraint("mrp_paise > 0", name=op.f("ck_sale_invoice_line_mrp_positive")),
        sa.CheckConstraint(
            "unit_price_paise >= 0",
            name=op.f("ck_sale_invoice_line_unit_price_non_negative"),
        ),
        sa.CheckConstraint(
            "discount_paise >= 0", name=op.f("ck_sale_invoice_line_discount_non_negative")
        ),
        sa.CheckConstraint(
            "discount_paise <= gross_paise",
            name=op.f("ck_sale_invoice_line_discount_within_gross"),
        ),
        sa.CheckConstraint(
            "gst_rate_basis_points >= 0 AND gst_rate_basis_points <= 10000",
            name=op.f("ck_sale_invoice_line_gst_rate_range"),
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["sale_invoice.id"],
            name=op.f("fk_sale_invoice_line_invoice_id_sale_invoice"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["product.id"],
            name=op.f("fk_sale_invoice_line_product_id_product"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batch.id"],
            name=op.f("fk_sale_invoice_line_batch_id_batch"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_invoice_line")),
    )
    op.create_index(op.f("ix_sale_invoice_line_invoice_id"), "sale_invoice_line", ["invoice_id"])
    op.create_index(op.f("ix_sale_invoice_line_product_id"), "sale_invoice_line", ["product_id"])
    op.create_table(
        "sale_payment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("reference", sa.String(length=60), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_sale_payment_amount_positive")),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["sale_invoice.id"],
            name=op.f("fk_sale_payment_invoice_id_sale_invoice"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_payment")),
    )
    op.create_index(op.f("ix_sale_payment_invoice_id"), "sale_payment", ["invoice_id"])


def downgrade() -> None:
    raise NotImplementedError("Migrations are forward-only.")
