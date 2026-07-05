"""Add timezone column to tenants."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0007_tenant_timezone"
down_revision = "0006_mfa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column("timezone", sa.String(), nullable=False, server_default=sa.text("'UTC'")),
    )


def downgrade() -> None:
    op.drop_column("tenants", "timezone")
