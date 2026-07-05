"""Initial schema.

This migration applies the full schema from the repository-level `schema.sql`.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op


# revision identifiers, used by Alembic.
revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Repository root `schema.sql` (host: .../Documents/schema.sql).
    # Container root after Dockerfile.backend copy: /app/schema.sql.
    schema_path = Path(__file__).resolve().parents[3] / "schema.sql"
    sql = schema_path.read_text(encoding="utf-8")
    op.execute(sql)


def downgrade() -> None:
    # Drop in dependency order.
    op.execute(
        """
        DROP TABLE IF EXISTS ai_query_log CASCADE;
        DROP TABLE IF EXISTS saved_reports CASCADE;
        DROP TABLE IF EXISTS metrics_cache CASCADE;
        DROP TABLE IF EXISTS queues CASCADE;
        DROP TABLE IF EXISTS agents CASCADE;
        DROP TABLE IF EXISTS interactions CASCADE;
        DROP TABLE IF EXISTS connectors CASCADE;
        DROP TABLE IF EXISTS users CASCADE;
        DROP TABLE IF EXISTS tenants CASCADE;
        """
    )

