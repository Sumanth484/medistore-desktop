"""Add rack, quarantine, stock counts and recall support.

Revision ID: 0012_inventory_control
Revises: 0011_cash_shifts
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_inventory_control"
down_revision: str | None = "0011_cash_shifts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("batch") as batch_op:
        batch_op.add_column(sa.Column("rack", sa.String(length=20), nullable=True))
        batch_op.add_column(
            sa.Column("is_quarantined", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("quarantine_reason", sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column("quarantined_at", sa.DateTime(), nullable=True))
        batch_op.create_index(op.f("ix_batch_rack"), ["rack"])

    op.create_table(
        "stock_count",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("rack", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("counted_by", sa.Uuid(), nullable=True),
        sa.Column("counted_at", sa.DateTime(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("reconciled_by", sa.Uuid(), nullable=True),
        sa.Column("reconciled_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "status IN ('draft', 'reviewed', 'reconciled')",
            name=op.f("ck_stock_count_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_stock_count_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["counted_by"],
            ["user.id"],
            name=op.f("fk_stock_count_counted_by_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["user.id"],
            name=op.f("fk_stock_count_reviewed_by_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reconciled_by"],
            ["user.id"],
            name=op.f("fk_stock_count_reconciled_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_count")),
    )
    op.create_index(op.f("ix_stock_count_rack"), "stock_count", ["rack"])
    op.create_index(op.f("ix_stock_count_status"), "stock_count", ["status"])

    op.create_table(
        "stock_count_line",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("count_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("system_qty_base", sa.Integer(), nullable=False),
        sa.Column("counted_qty_base", sa.Integer(), nullable=True),
        sa.Column("difference_qty_base", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "system_qty_base >= 0",
            name=op.f("ck_stock_count_line_system_qty_non_negative"),
        ),
        sa.CheckConstraint(
            "counted_qty_base IS NULL OR counted_qty_base >= 0",
            name=op.f("ck_stock_count_line_counted_qty_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["count_id"],
            ["stock_count.id"],
            name=op.f("fk_stock_count_line_count_id_stock_count"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batch.id"],
            name=op.f("fk_stock_count_line_batch_id_batch"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["product.id"],
            name=op.f("fk_stock_count_line_product_id_product"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_count_line")),
        sa.UniqueConstraint("count_id", "batch_id", name=op.f("uq_stock_count_line_count_batch")),
    )
    op.create_index(op.f("ix_stock_count_line_count_id"), "stock_count_line", ["count_id"])
    op.create_index(op.f("ix_stock_count_line_batch_id"), "stock_count_line", ["batch_id"])


def downgrade() -> None:
    raise NotImplementedError("Migrations are forward-only.")
