"""Add business units and BU access fields."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0002_business_units"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "business_units",
        sa.Column("bu_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.tenant_id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("parent_bu_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("business_units.bu_id"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("idx_business_units_tenant", "business_units", ["tenant_id"])
    op.create_index("idx_business_units_parent", "business_units", ["tenant_id", "parent_bu_id"])

    # users.bu_ids JSONB access list (empty array = unrestricted)
    op.add_column(
        "users",
        sa.Column("bu_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )

    # agents.bu_id FK
    op.add_column("agents", sa.Column("bu_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_agents_bu_id", "agents", "business_units", ["bu_id"], ["bu_id"])
    op.create_index("idx_agents_bu", "agents", ["tenant_id", "bu_id"])

    # queues.bu_id FK
    op.add_column("queues", sa.Column("bu_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_queues_bu_id", "queues", "business_units", ["bu_id"], ["bu_id"])
    op.create_index("idx_queues_bu", "queues", ["tenant_id", "bu_id"])


def downgrade() -> None:
    op.drop_index("idx_queues_bu", table_name="queues")
    op.drop_constraint("fk_queues_bu_id", "queues", type_="foreignkey")
    op.drop_column("queues", "bu_id")

    op.drop_index("idx_agents_bu", table_name="agents")
    op.drop_constraint("fk_agents_bu_id", "agents", type_="foreignkey")
    op.drop_column("agents", "bu_id")

    op.drop_column("users", "bu_ids")

    op.drop_index("idx_business_units_parent", table_name="business_units")
    op.drop_index("idx_business_units_tenant", table_name="business_units")
    op.drop_table("business_units")

