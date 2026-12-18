"""Create stock tables: batch and append-only stock_ledger.

Revision ID: 0006_stock_ledger
Revises: 0005_catalogue
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_stock_ledger"
down_revision: str | None = "0005_catalogue"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "batch",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("batch_no", sa.String(length=40), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("mrp_paise", sa.Integer(), nullable=False),
        sa.Column("purchase_rate_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("qty_on_hand", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("mrp_paise > 0", name=op.f("ck_batch_mrp_positive")),
        sa.CheckConstraint(
            "purchase_rate_paise >= 0", name=op.f("ck_batch_purchase_rate_non_negative")
        ),
        sa.CheckConstraint("qty_on_hand >= 0", name=op.f("ck_batch_qty_on_hand_non_negative")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["product.id"],
            name=op.f("fk_batch_product_id_product"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_batch")),
        sa.UniqueConstraint(
            "product_id", "batch_no", "expiry_date", name="uq_batch_product_batch_no_expiry"
        ),
    )
    op.create_index(op.f("ix_batch_product_id"), "batch", ["product_id"])
    op.create_index(op.f("ix_batch_expiry_date"), "batch", ["expiry_date"])
    op.create_table(
        "stock_ledger",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("movement_type", sa.String(length=30), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("reference_type", sa.String(length=30), nullable=True),
        sa.Column("reference_id", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "quantity_delta <> 0", name=op.f("ck_stock_ledger_quantity_delta_non_zero")
        ),
        sa.CheckConstraint("balance_after >= 0", name=op.f("ck_stock_ledger_balance_non_negative")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["product.id"],
            name=op.f("fk_stock_ledger_product_id_product"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batch.id"],
            name=op.f("fk_stock_ledger_batch_id_batch"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_stock_ledger_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_ledger")),
    )
    op.create_index(op.f("ix_stock_ledger_product_id"), "stock_ledger", ["product_id"])
    op.create_index(op.f("ix_stock_ledger_batch_id"), "stock_ledger", ["batch_id"])
    op.create_index(op.f("ix_stock_ledger_movement_type"), "stock_ledger", ["movement_type"])
    op.create_index(op.f("ix_stock_ledger_created_at"), "stock_ledger", ["created_at"])


def downgrade() -> None:
    raise NotImplementedError("Migrations are forward-only.")
