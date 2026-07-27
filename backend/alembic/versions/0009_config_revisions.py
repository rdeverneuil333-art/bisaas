"""Add revision history tables for saved reports and dashboards."""

from __future__ import annotations

from alembic import op

revision = "0009_config_revisions"
down_revision = "0008_saved_dashboards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS report_revisions (
          revision_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          report_id UUID NOT NULL REFERENCES saved_reports(report_id) ON DELETE CASCADE,
          tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
          version_number INTEGER NOT NULL,
          name VARCHAR NOT NULL,
          description TEXT,
          config JSONB NOT NULL DEFAULT '{}'::jsonb,
          schedule JSONB NOT NULL DEFAULT '{}'::jsonb,
          changed_by UUID NOT NULL REFERENCES users(user_id),
          change_note VARCHAR,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CONSTRAINT uq_report_revisions_report_version UNIQUE (report_id, version_number)
        );
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_report_revisions_report ON report_revisions(report_id, version_number DESC);"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS dashboard_revisions (
          revision_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          dashboard_id UUID NOT NULL REFERENCES saved_dashboards(dashboard_id) ON DELETE CASCADE,
          tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
          version_number INTEGER NOT NULL,
          name VARCHAR NOT NULL,
          description TEXT,
          config JSONB NOT NULL DEFAULT '{}'::jsonb,
          changed_by UUID NOT NULL REFERENCES users(user_id),
          change_note VARCHAR,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CONSTRAINT uq_dashboard_revisions_dashboard_version UNIQUE (dashboard_id, version_number)
        );
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_dashboard_revisions_dashboard ON dashboard_revisions(dashboard_id, version_number DESC);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS dashboard_revisions CASCADE;")
    op.execute("DROP TABLE IF EXISTS report_revisions CASCADE;")
