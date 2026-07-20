"""Add saved_dashboards table for custom dashboard builder."""

from __future__ import annotations

from alembic import op

revision = "0008_saved_dashboards"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_dashboards (
          dashboard_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
          owner_id UUID NOT NULL REFERENCES users(user_id),
          name VARCHAR NOT NULL,
          description TEXT,
          config JSONB NOT NULL DEFAULT '{}'::jsonb,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_saved_dashboards_tenant ON saved_dashboards(tenant_id);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS saved_dashboards CASCADE;")
