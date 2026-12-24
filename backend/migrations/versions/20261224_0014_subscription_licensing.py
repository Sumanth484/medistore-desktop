"""Add local subscription certificate and validation settings.

Revision ID: 0014_subscription_licensing
Revises: 0013_print_jobs
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014_subscription_licensing"
down_revision: str | None = "0013_print_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Certificates, validation timestamps and high-water time use the existing setting table.
    pass


def downgrade() -> None:
    raise NotImplementedError("Migrations are forward-only.")
