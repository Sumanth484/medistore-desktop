"""Create purchase tables: supplier, purchase_invoice, purchase_invoice_line,
supplier_payment, purchase_return and purchase_return_line.

Revision ID: 0007_purchases
Revises: 0006_stock_ledger
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_purchases"
down_revision: str | None = "0006_stock_ledger"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "supplier",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("gstin", sa.String(length=15), nullable=True),
        sa.Column("address", sa.String(length=300), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier")),
        sa.UniqueConstraint("name", name=op.f("uq_supplier_name")),
    )
    op.create_table(
        "purchase_invoice",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_no", sa.String(length=40), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_invoice_no", sa.String(length=60), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("subtotal_paise", sa.Integer(), nullable=False),
        sa.Column("tax_paise", sa.Integer(), nullable=False),
        sa.Column("total_paise", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "subtotal_paise >= 0", name=op.f("ck_purchase_invoice_subtotal_non_negative")
        ),
        sa.CheckConstraint("tax_paise >= 0", name=op.f("ck_purchase_invoice_tax_non_negative")),
        sa.CheckConstraint("total_paise >= 0", name=op.f("ck_purchase_invoice_total_non_negative")),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["supplier.id"],
            name=op.f("fk_purchase_invoice_supplier_id_supplier"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_purchase_invoice_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_invoice")),
        sa.UniqueConstraint("invoice_no", name=op.f("uq_purchase_invoice_invoice_no")),
        sa.UniqueConstraint(
            "supplier_id", "supplier_invoice_no", name="uq_purchase_invoice_supplier_invoice"
        ),
    )
    op.create_index(op.f("ix_purchase_invoice_supplier_id"), "purchase_invoice", ["supplier_id"])
    op.create_index(op.f("ix_purchase_invoice_invoice_date"), "purchase_invoice", ["invoice_date"])
    op.create_table(
        "purchase_invoice_line",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("batch_no", sa.String(length=40), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("quantity_base", sa.Integer(), nullable=False),
        sa.Column("free_qty_base", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("purchase_rate_paise", sa.Integer(), nullable=False),
        sa.Column("gst_rate_basis_points", sa.Integer(), nullable=False),
        sa.Column("line_total_paise", sa.Integer(), nullable=False),
        sa.Column("tax_amount_paise", sa.Integer(), nullable=False),
        sa.Column("total_paise", sa.Integer(), nullable=False),
        sa.Column("effective_cost_paise", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "quantity_base > 0", name=op.f("ck_purchase_invoice_line_quantity_positive")
        ),
        sa.CheckConstraint(
            "free_qty_base >= 0", name=op.f("ck_purchase_invoice_line_free_qty_non_negative")
        ),
        sa.CheckConstraint(
            "purchase_rate_paise >= 0",
            name=op.f("ck_purchase_invoice_line_rate_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["purchase_invoice.id"],
            name=op.f("fk_purchase_invoice_line_invoice_id_purchase_invoice"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["product.id"],
            name=op.f("fk_purchase_invoice_line_product_id_product"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batch.id"],
            name=op.f("fk_purchase_invoice_line_batch_id_batch"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_invoice_line")),
    )
    op.create_index(
        op.f("ix_purchase_invoice_line_invoice_id"), "purchase_invoice_line", ["invoice_id"]
    )
    op.create_index(
        op.f("ix_purchase_invoice_line_product_id"), "purchase_invoice_line", ["product_id"]
    )
    op.create_table(
        "supplier_payment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("reference", sa.String(length=60), nullable=True),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_supplier_payment_amount_positive")),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["supplier.id"],
            name=op.f("fk_supplier_payment_supplier_id_supplier"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_supplier_payment_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_payment")),
    )
    op.create_index(op.f("ix_supplier_payment_supplier_id"), "supplier_payment", ["supplier_id"])
    op.create_table(
        "purchase_return",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("debit_note_no", sa.String(length=40), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=False),
        sa.Column("total_paise", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("total_paise >= 0", name=op.f("ck_purchase_return_total_non_negative")),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["supplier.id"],
            name=op.f("fk_purchase_return_supplier_id_supplier"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["purchase_invoice.id"],
            name=op.f("fk_purchase_return_invoice_id_purchase_invoice"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_purchase_return_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_return")),
        sa.UniqueConstraint("debit_note_no", name=op.f("uq_purchase_return_debit_note_no")),
    )
    op.create_index(op.f("ix_purchase_return_supplier_id"), "purchase_return", ["supplier_id"])
    op.create_index(op.f("ix_purchase_return_invoice_id"), "purchase_return", ["invoice_id"])
    op.create_table(
        "purchase_return_line",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("return_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_line_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("quantity_base", sa.Integer(), nullable=False),
        sa.Column("line_total_paise", sa.Integer(), nullable=False),
        sa.Column("tax_amount_paise", sa.Integer(), nullable=False),
        sa.Column("total_paise", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "quantity_base > 0", name=op.f("ck_purchase_return_line_quantity_positive")
        ),
        sa.ForeignKeyConstraint(
            ["return_id"],
            ["purchase_return.id"],
            name=op.f("fk_purchase_return_line_return_id_purchase_return"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invoice_line_id"],
            ["purchase_invoice_line.id"],
            name=op.f("fk_purchase_return_line_invoice_line_id_purchase_invoice_line"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["product.id"],
            name=op.f("fk_purchase_return_line_product_id_product"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batch.id"],
            name=op.f("fk_purchase_return_line_batch_id_batch"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_return_line")),
    )
    op.create_index(
        op.f("ix_purchase_return_line_return_id"), "purchase_return_line", ["return_id"]
    )


def downgrade() -> None:
    raise NotImplementedError("Migrations are forward-only.")
