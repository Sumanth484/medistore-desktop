"""Create customer tables: customer, customer_payment and customer_ledger,
and add customer_id and paid_paise to sale_invoice.

Revision ID: 0010_customers_credit
Revises: 0009_sales_returns
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_customers_credit"
down_revision: str | None = "0009_sales_returns"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "customer",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=False),
        sa.Column("credit_limit_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "credit_limit_paise >= 0", name=op.f("ck_customer_credit_limit_non_negative")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer")),
        sa.UniqueConstraint("phone", name=op.f("uq_customer_phone")),
    )
    op.create_index(op.f("ix_customer_name"), "customer", ["name"])
    op.create_index(op.f("ix_customer_phone"), "customer", ["phone"])
    op.create_table(
        "customer_payment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("received_on", sa.Date(), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("reference", sa.String(length=60), nullable=True),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_customer_payment_amount_positive")),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customer.id"],
            name=op.f("fk_customer_payment_customer_id_customer"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_customer_payment_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_payment")),
    )
    op.create_index(op.f("ix_customer_payment_customer_id"), "customer_payment", ["customer_id"])
    op.create_index(op.f("ix_customer_payment_received_on"), "customer_payment", ["received_on"])
    op.create_table(
        "customer_ledger",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("entry_type", sa.String(length=20), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("reference_type", sa.String(length=30), nullable=True),
        sa.Column("reference_id", sa.String(length=64), nullable=True),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("amount_paise <> 0", name=op.f("ck_customer_ledger_amount_non_zero")),
        sa.CheckConstraint(
            "balance_after >= 0", name=op.f("ck_customer_ledger_balance_non_negative")
        ),
        sa.CheckConstraint(
            "entry_type IN ('sale', 'collection', 'return')",
            name=op.f("ck_customer_ledger_entry_type_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customer.id"],
            name=op.f("fk_customer_ledger_customer_id_customer"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user.id"],
            name=op.f("fk_customer_ledger_created_by_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_ledger")),
    )
    op.create_index(op.f("ix_customer_ledger_customer_id"), "customer_ledger", ["customer_id"])
    op.create_index(op.f("ix_customer_ledger_entry_type"), "customer_ledger", ["entry_type"])
    op.create_index(op.f("ix_customer_ledger_created_at"), "customer_ledger", ["created_at"])
    op.add_column("sale_invoice", sa.Column("customer_id", sa.Uuid(), nullable=True))
    op.add_column(
        "sale_invoice",
        sa.Column("paid_paise", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(op.f("ix_sale_invoice_customer_id"), "sale_invoice", ["customer_id"])
    op.execute(
        "UPDATE sale_invoice SET paid_paise = COALESCE("
        "(SELECT SUM(amount_paise) FROM sale_payment "
        "WHERE sale_payment.invoice_id = sale_invoice.id), 0) "
        "WHERE status = 'finalised'"
    )


def downgrade() -> None:
    raise NotImplementedError("Migrations are forward-only.")
