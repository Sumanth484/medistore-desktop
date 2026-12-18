"""Create cash shift tables: cash_shift and cash_movement.

Revision ID: 0011_cash_shifts
Revises: 0010_customers_credit
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_cash_shifts"
down_revision: str | None = "0010_customers_credit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cash_shift",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("counter_name", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("opening_float_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("opened_by", sa.Uuid(), nullable=True),
        sa.Column("opened_at", sa.DateTime(), nullable=False),
        sa.Column("closed_by", sa.Uuid(), nullable=True),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("expected_cash_paise", sa.Integer(), nullable=True),
        sa.Column("counted_cash_paise", sa.Integer(), nullable=True),
        sa.Column("difference_paise", sa.Integer(), nullable=True),
        sa.Column("closing_note", sa.String(length=200), nullable=True),
        sa.CheckConstraint(
            "opening_float_paise >= 0", name=op.f("ck_cash_shift_opening_float_non_negative")
        ),
        sa.CheckConstraint(
            "counted_cash_paise IS NULL OR counted_cash_paise >= 0",
            name=op.f("ck_cash_shift_counted_non_negative"),
        ),
        sa.CheckConstraint("status IN ('open', 'closed')", name=op.f("ck_cash_shift_status_valid")),
        sa.ForeignKeyConstraint(
            ["opened_by"],
            ["user.id"],
            name=op.f("fk_cash_shift_opened_by_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["closed_by"],
            ["user.id"],
            name=op.f("fk_cash_shift_closed_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cash_shift")),
    )
    op.create_index(op.f("ix_cash_shift_counter_name"), "cash_shift", ["counter_name"])
    op.create_index(op.f("ix_cash_shift_status"), "cash_shift", ["status"])
    op.create_index(op.f("ix_cash_shift_opened_at"), "cash_shift", ["opened_at"])
    op.create_table(
        "cash_movement",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shift_id", sa.Uuid(), nullable=False),
        sa.Column("movement_type", sa.String(length=20), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("happened_at", sa.DateTime(), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=False),
        sa.Column("reference", sa.String(length=60), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_cash_movement_amount_positive")),
        sa.CheckConstraint(
            "movement_type IN ('expense', 'withdrawal')",
            name=op.f("ck_cash_movement_movement_type_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["shift_id"],
            ["cash_shift.id"],
            name=op.f("fk_cash_movement_shift_id_cash_shift"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_cash_movement_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cash_movement")),
    )
    op.create_index(op.f("ix_cash_movement_shift_id"), "cash_movement", ["shift_id"])


def downgrade() -> None:
    raise NotImplementedError("Migrations are forward-only.")
