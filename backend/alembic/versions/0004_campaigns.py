"""Add campaigns, campaign_contacts, and outbound interaction fields."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0004_campaigns"
down_revision = "0003_dispositions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "campaigns",
        sa.Column(
            "campaign_id",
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
        sa.Column("external_id", sa.String(), nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("campaign_type", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("target_list_size", sa.Integer(), nullable=True),
        sa.Column("dial_mode", sa.String(), nullable=True),
        sa.Column("caller_id", sa.String(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint(
            "campaign_type IN ('preview','progressive','predictive','manual')",
            name="ck_campaigns_campaign_type",
        ),
        sa.CheckConstraint(
            "status IN ('active','paused','completed','draft')",
            name="ck_campaigns_status",
        ),
        sa.UniqueConstraint("tenant_id", "external_id", "connector_id", name="uq_campaigns_tenant_external_connector"),
    )
    op.create_index("idx_campaigns_tenant_status", "campaigns", ["tenant_id", "status"])

    op.create_table(
        "campaign_contacts",
        sa.Column(
            "contact_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.tenant_id"), nullable=False),
        sa.Column(
            "campaign_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("campaigns.campaign_id"),
            nullable=False,
        ),
        sa.Column("external_id", sa.String(), nullable=True),
        sa.Column("phone_number", sa.String(), nullable=False),
        sa.Column("first_name", sa.String(), nullable=True),
        sa.Column("last_name", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("custom_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint(
            "status IN ('pending','dialling','contacted','dnc','exhausted')",
            name="ck_campaign_contacts_status",
        ),
    )
    op.create_index("idx_campaign_contacts_campaign_status", "campaign_contacts", ["campaign_id", "status"])

    op.add_column(
        "interactions",
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "interactions",
        sa.Column("is_outbound_campaign", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("interactions", sa.Column("dial_attempt_number", sa.Integer(), nullable=True))
    op.add_column("interactions", sa.Column("right_party_contact", sa.Boolean(), nullable=True))
    op.create_foreign_key(
        "fk_interactions_campaign_id",
        "interactions",
        "campaigns",
        ["campaign_id"],
        ["campaign_id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_interactions_tenant_campaign", "interactions", ["tenant_id", "campaign_id"])
    op.create_index(
        "idx_interactions_tenant_outbound_campaign",
        "interactions",
        ["tenant_id", "is_outbound_campaign"],
    )


def downgrade() -> None:
    op.drop_index("idx_interactions_tenant_outbound_campaign", table_name="interactions")
    op.drop_index("idx_interactions_tenant_campaign", table_name="interactions")
    op.drop_constraint("fk_interactions_campaign_id", "interactions", type_="foreignkey")
    op.drop_column("interactions", "right_party_contact")
    op.drop_column("interactions", "dial_attempt_number")
    op.drop_column("interactions", "is_outbound_campaign")
    op.drop_column("interactions", "campaign_id")

    op.drop_index("idx_campaign_contacts_campaign_status", table_name="campaign_contacts")
    op.drop_table("campaign_contacts")

    op.drop_index("idx_campaigns_tenant_status", table_name="campaigns")
    op.drop_table("campaigns")
