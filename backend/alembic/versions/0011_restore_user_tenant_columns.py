"""Restore schema from migrations 0003-0007 that this branch dropped.

schema.sql (applied by 0001) covers business units (0002) but not:
- 0003 dispositions table and interactions.disposition_* columns
- 0004 campaigns / campaign_contacts tables and interactions campaign columns
- 0005 users.agent_id
- 0006 MFA columns on users and tenants
- 0007 tenants.timezone
It also limits users.role to four roles, while the app and seed use 'agent'.

The ORM models require all of these, so login, seeding and the disposition
and campaign pages fail without them. Every statement is idempotent so this
is safe on databases where seed.py already patched part of the schema.
asyncpg allows only one statement per execute.
"""

from __future__ import annotations

from alembic import op

revision = "0011_restore_user_tenant_columns"
down_revision = "0010_queue_short_abandon"
branch_labels = None
depends_on = None


UPGRADE = [
    # 0005-0007: user and tenant columns
    "ALTER TABLE users"
    " ADD COLUMN IF NOT EXISTS agent_id VARCHAR,"
    " ADD COLUMN IF NOT EXISTS mfa_enabled BOOLEAN NOT NULL DEFAULT false,"
    " ADD COLUMN IF NOT EXISTS mfa_secret VARCHAR,"
    " ADD COLUMN IF NOT EXISTS mfa_verified_at TIMESTAMPTZ",
    "ALTER TABLE tenants"
    " ADD COLUMN IF NOT EXISTS mfa_required BOOLEAN NOT NULL DEFAULT false,"
    " ADD COLUMN IF NOT EXISTS timezone VARCHAR NOT NULL DEFAULT 'UTC'",
    # Allow the 'agent' role
    "ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check",
    "ALTER TABLE users ADD CONSTRAINT users_role_check"
    " CHECK (role IN ('admin','supervisor','analyst','viewer','agent'))",
    # 0003: dispositions
    """
    CREATE TABLE IF NOT EXISTS dispositions (
      disposition_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
      connector_id UUID REFERENCES connectors(connector_id) ON DELETE SET NULL,
      external_id VARCHAR NOT NULL,
      name VARCHAR NOT NULL,
      category VARCHAR,
      is_active BOOLEAN NOT NULL DEFAULT true,
      display_order INTEGER NOT NULL DEFAULT 0,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      CONSTRAINT uq_dispositions_tenant_external_connector UNIQUE (tenant_id, external_id, connector_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_dispositions_tenant ON dispositions(tenant_id)",
    # 0004: campaigns
    """
    CREATE TABLE IF NOT EXISTS campaigns (
      campaign_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
      connector_id UUID REFERENCES connectors(connector_id) ON DELETE SET NULL,
      external_id VARCHAR,
      name VARCHAR NOT NULL,
      campaign_type VARCHAR NOT NULL,
      status VARCHAR NOT NULL DEFAULT 'draft',
      start_date DATE,
      end_date DATE,
      target_list_size INTEGER,
      dial_mode VARCHAR,
      caller_id VARCHAR,
      is_active BOOLEAN NOT NULL DEFAULT true,
      settings JSONB,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      CONSTRAINT ck_campaigns_campaign_type CHECK (campaign_type IN ('preview','progressive','predictive','manual')),
      CONSTRAINT ck_campaigns_status CHECK (status IN ('active','paused','completed','draft')),
      CONSTRAINT uq_campaigns_tenant_external_connector UNIQUE (tenant_id, external_id, connector_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_campaigns_tenant_status ON campaigns(tenant_id, status)",
    """
    CREATE TABLE IF NOT EXISTS campaign_contacts (
      contact_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
      campaign_id UUID NOT NULL REFERENCES campaigns(campaign_id),
      external_id VARCHAR,
      phone_number VARCHAR NOT NULL,
      first_name VARCHAR,
      last_name VARCHAR,
      status VARCHAR NOT NULL DEFAULT 'pending',
      attempt_count INTEGER NOT NULL DEFAULT 0,
      last_attempt_at TIMESTAMPTZ,
      next_attempt_at TIMESTAMPTZ,
      custom_fields JSONB,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      CONSTRAINT ck_campaign_contacts_status CHECK (status IN ('pending','dialling','contacted','dnc','exhausted'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_campaign_contacts_campaign_status ON campaign_contacts(campaign_id, status)",
    # 0003/0004: interaction columns
    "ALTER TABLE interactions"
    " ADD COLUMN IF NOT EXISTS disposition_id UUID,"
    " ADD COLUMN IF NOT EXISTS disposition_name VARCHAR,"
    " ADD COLUMN IF NOT EXISTS campaign_id UUID,"
    " ADD COLUMN IF NOT EXISTS is_outbound_campaign BOOLEAN NOT NULL DEFAULT false,"
    " ADD COLUMN IF NOT EXISTS dial_attempt_number INTEGER,"
    " ADD COLUMN IF NOT EXISTS right_party_contact BOOLEAN",
    """
    DO $$ BEGIN
      ALTER TABLE interactions ADD CONSTRAINT fk_interactions_disposition_id
        FOREIGN KEY (disposition_id) REFERENCES dispositions(disposition_id) ON DELETE SET NULL;
    EXCEPTION WHEN duplicate_object THEN NULL;
    END $$
    """,
    """
    DO $$ BEGIN
      ALTER TABLE interactions ADD CONSTRAINT fk_interactions_campaign_id
        FOREIGN KEY (campaign_id) REFERENCES campaigns(campaign_id) ON DELETE SET NULL;
    EXCEPTION WHEN duplicate_object THEN NULL;
    END $$
    """,
    "CREATE INDEX IF NOT EXISTS idx_interactions_tenant_disposition ON interactions(tenant_id, disposition_id)",
    "CREATE INDEX IF NOT EXISTS idx_interactions_tenant_campaign ON interactions(tenant_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_interactions_tenant_outbound_campaign ON interactions(tenant_id, is_outbound_campaign)",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    # Intentionally a no-op: these objects are part of the baseline schema the
    # app requires, and seed.py may have created them before this migration ran.
    pass
