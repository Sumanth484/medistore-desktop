"""Add print_job table for thermal printer submission attempts.

Revision ID: 0013_print_jobs
Revises: 0012_inventory_control
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_print_jobs"
down_revision: str | None = "0012_inventory_control"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "print_job",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=True),
        sa.Column("windows_job_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("copies", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.String(length=300), nullable=True),
        sa.Column("request_key", sa.String(length=64), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('submitted', 'failed')", name=op.f("ck_print_job_status_valid")
        ),
        sa.CheckConstraint("attempt >= 1", name=op.f("ck_print_job_attempt_positive")),
        sa.CheckConstraint("copies >= 1", name=op.f("ck_print_job_copies_positive")),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["sale_invoice.id"],
            name=op.f("fk_print_job_invoice_id_sale_invoice"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_print_job_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_print_job")),
        sa.UniqueConstraint("request_key", name=op.f("uq_print_job_request_key")),
    )
    op.create_index(op.f("ix_print_job_invoice_id"), "print_job", ["invoice_id"])
    op.create_index(op.f("ix_print_job_created_at"), "print_job", ["created_at"])


def downgrade() -> None:
    raise NotImplementedError("Migrations are forward-only.")
