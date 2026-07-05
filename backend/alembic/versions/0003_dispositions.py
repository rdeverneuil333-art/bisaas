"""Add dispositions table and interaction disposition fields."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0003_dispositions"
down_revision = "0002_business_units"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dispositions",
        sa.Column(
            "disposition_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.tenant_id"), nullable=False),
        sa.Column(
            "connector_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("connectors.connector_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("external_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("tenant_id", "external_id", "connector_id", name="uq_dispositions_tenant_external_connector"),
    )
    op.create_index("idx_dispositions_tenant", "dispositions", ["tenant_id"])

    op.add_column(
        "interactions",
        sa.Column("disposition_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column("interactions", sa.Column("disposition_name", sa.String(), nullable=True))
    op.create_foreign_key(
        "fk_interactions_disposition_id",
        "interactions",
        "dispositions",
        ["disposition_id"],
        ["disposition_id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_interactions_tenant_disposition", "interactions", ["tenant_id", "disposition_id"])


def downgrade() -> None:
    op.drop_index("idx_interactions_tenant_disposition", table_name="interactions")
    op.drop_constraint("fk_interactions_disposition_id", "interactions", type_="foreignkey")
    op.drop_column("interactions", "disposition_name")
    op.drop_column("interactions", "disposition_id")

    op.drop_index("idx_dispositions_tenant", table_name="dispositions")
    op.drop_table("dispositions")
