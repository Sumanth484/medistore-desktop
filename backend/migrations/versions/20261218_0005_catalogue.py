"""Create catalogue tables: manufacturer, salt, tax_rate, product, composition,
pack_unit and number_series.

Revision ID: 0005_catalogue
Revises: 0004_shop_settings
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_catalogue"
down_revision: str | None = "0004_shop_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "manufacturer",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_manufacturer")),
        sa.UniqueConstraint("name", name=op.f("uq_manufacturer_name")),
    )
    op.create_table(
        "salt",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_salt")),
        sa.UniqueConstraint("name", name=op.f("uq_salt_name")),
    )
    op.create_table(
        "tax_rate",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("rate_basis_points", sa.Integer(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "rate_basis_points >= 0 AND rate_basis_points <= 10000",
            name=op.f("ck_tax_rate_rate_range"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tax_rate")),
        sa.UniqueConstraint(
            "rate_basis_points",
            "effective_from",
            name="uq_tax_rate_rate_effective_from",
        ),
    )
    op.create_table(
        "product",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("product_type", sa.String(length=20), nullable=False, server_default="medicine"),
        sa.Column("manufacturer_id", sa.Uuid(), nullable=True),
        sa.Column("base_unit", sa.String(length=20), nullable=False),
        sa.Column("hsn_code", sa.String(length=8), nullable=True),
        sa.Column("schedule", sa.String(length=4), nullable=True),
        sa.Column("gst_rate_basis_points", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "gst_rate_basis_points >= 0 AND gst_rate_basis_points <= 10000",
            name=op.f("ck_product_gst_rate_range"),
        ),
        sa.ForeignKeyConstraint(
            ["manufacturer_id"],
            ["manufacturer.id"],
            name=op.f("fk_product_manufacturer_id_manufacturer"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product")),
    )
    op.create_index(op.f("ix_product_manufacturer_id"), "product", ["manufacturer_id"])
    op.create_index(op.f("ix_product_name"), "product", ["name"])
    op.create_table(
        "product_composition",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("salt_id", sa.Uuid(), nullable=False),
        sa.Column("strength", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["product.id"],
            name=op.f("fk_product_composition_product_id_product"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["salt_id"],
            ["salt.id"],
            name=op.f("fk_product_composition_salt_id_salt"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("product_id", "salt_id", name=op.f("pk_product_composition")),
    )
    op.create_table(
        "pack_unit",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=30), nullable=False),
        sa.Column("factor", sa.Integer(), nullable=False),
        sa.Column("barcode", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("factor > 0", name=op.f("ck_pack_unit_factor_positive")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["product.id"],
            name=op.f("fk_pack_unit_product_id_product"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pack_unit")),
        sa.UniqueConstraint("barcode", name=op.f("uq_pack_unit_barcode")),
    )
    op.create_index(op.f("ix_pack_unit_product_id"), "pack_unit", ["product_id"])
    op.create_table(
        "number_series",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("doc_type", sa.String(length=30), nullable=False),
        sa.Column("financial_year", sa.String(length=7), nullable=False),
        sa.Column("prefix", sa.String(length=20), nullable=False, server_default=""),
        sa.Column("next_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("width", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("next_number >= 1", name=op.f("ck_number_series_next_number_positive")),
        sa.CheckConstraint("width >= 1 AND width <= 10", name=op.f("ck_number_series_width_range")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_number_series")),
        sa.UniqueConstraint(
            "doc_type",
            "financial_year",
            name="uq_number_series_doc_type_financial_year",
        ),
    )


def downgrade() -> None:
    raise NotImplementedError("Migrations are forward-only.")
