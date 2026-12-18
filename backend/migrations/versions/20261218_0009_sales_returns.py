"""Create sales return tables: sale_return and sale_return_line.

Revision ID: 0009_sales_returns
Revises: 0008_billing
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_sales_returns"
down_revision: str | None = "0008_billing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sale_return",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("credit_note_no", sa.String(length=40), nullable=False),
        sa.Column("financial_year", sa.String(length=7), nullable=False),
        sa.Column("request_key", sa.String(length=64), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=False),
        sa.Column("refund_mode", sa.String(length=20), nullable=False),
        sa.Column("refund_reference", sa.String(length=60), nullable=True),
        sa.Column("taxable_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tax_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cgst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sgst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("igst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("taxable_paise >= 0", name=op.f("ck_sale_return_taxable_non_negative")),
        sa.CheckConstraint("tax_paise >= 0", name=op.f("ck_sale_return_tax_non_negative")),
        sa.CheckConstraint("cgst_paise >= 0", name=op.f("ck_sale_return_cgst_non_negative")),
        sa.CheckConstraint("sgst_paise >= 0", name=op.f("ck_sale_return_sgst_non_negative")),
        sa.CheckConstraint("igst_paise >= 0", name=op.f("ck_sale_return_igst_non_negative")),
        sa.CheckConstraint("total_paise >= 0", name=op.f("ck_sale_return_total_non_negative")),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["sale_invoice.id"],
            name=op.f("fk_sale_return_invoice_id_sale_invoice"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_sale_return_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_return")),
        sa.UniqueConstraint("request_key", name=op.f("uq_sale_return_request_key")),
        sa.UniqueConstraint(
            "financial_year", "credit_note_no", name="uq_sale_return_fy_credit_note_no"
        ),
    )
    op.create_index(op.f("ix_sale_return_invoice_id"), "sale_return", ["invoice_id"])
    op.create_index(op.f("ix_sale_return_return_date"), "sale_return", ["return_date"])
    op.create_table(
        "sale_return_line",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("return_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("invoice_line_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("quantity_base", sa.Integer(), nullable=False),
        sa.Column("restock", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("gst_rate_basis_points", sa.Integer(), nullable=False),
        sa.Column("taxable_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tax_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cgst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sgst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("igst_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("quantity_base > 0", name=op.f("ck_sale_return_line_quantity_positive")),
        sa.CheckConstraint(
            "gst_rate_basis_points >= 0 AND gst_rate_basis_points <= 10000",
            name=op.f("ck_sale_return_line_gst_rate_range"),
        ),
        sa.ForeignKeyConstraint(
            ["return_id"],
            ["sale_return.id"],
            name=op.f("fk_sale_return_line_return_id_sale_return"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invoice_line_id"],
            ["sale_invoice_line.id"],
            name=op.f("fk_sale_return_line_invoice_line_id_sale_invoice_line"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["product.id"],
            name=op.f("fk_sale_return_line_product_id_product"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batch.id"],
            name=op.f("fk_sale_return_line_batch_id_batch"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_return_line")),
    )
    op.create_index(op.f("ix_sale_return_line_return_id"), "sale_return_line", ["return_id"])
    op.create_index(
        op.f("ix_sale_return_line_invoice_line_id"),
        "sale_return_line",
        ["invoice_line_id"],
    )


def downgrade() -> None:
    raise NotImplementedError("Migrations are forward-only.")
