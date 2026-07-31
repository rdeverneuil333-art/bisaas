"""Add per-queue short abandon threshold."""

from __future__ import annotations

from alembic import op

revision = "0010_queue_short_abandon"
down_revision = "0009_config_revisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE queues
        ADD COLUMN IF NOT EXISTS short_abandon_seconds INT NOT NULL DEFAULT 10;
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE queues DROP COLUMN IF EXISTS short_abandon_seconds;")
