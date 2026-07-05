"""Add agent_id column to users."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0005_user_agent_id"
down_revision = "0004_campaigns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("agent_id", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "agent_id")
