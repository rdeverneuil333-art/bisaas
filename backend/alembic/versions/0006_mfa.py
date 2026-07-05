"""Add MFA columns to users and tenants."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0006_mfa"
down_revision = "0005_user_agent_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("users", sa.Column("mfa_secret", sa.String(), nullable=True))
    op.add_column("users", sa.Column("mfa_verified_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column(
        "tenants",
        sa.Column("mfa_required", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("tenants", "mfa_required")

    op.drop_column("users", "mfa_verified_at")
    op.drop_column("users", "mfa_secret")
    op.drop_column("users", "mfa_enabled")
