-- CCaaS Analytics BI platform schema
-- Multi-tenancy v1: tenant isolation is enforced in the application layer (no PostgreSQL RLS).

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Tenants
CREATE TABLE IF NOT EXISTS tenants (
  tenant_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name VARCHAR NOT NULL,
  slug VARCHAR NOT NULL UNIQUE,
  plan_tier VARCHAR NOT NULL,
  is_active BOOL NOT NULL DEFAULT TRUE,
  settings JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT tenants_plan_tier_check CHECK (plan_tier IN ('starter','pro','enterprise'))
);

-- Users
CREATE TABLE IF NOT EXISTS users (
  user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
  email VARCHAR NOT NULL UNIQUE,
  hashed_password VARCHAR NOT NULL,
  full_name VARCHAR,
  role VARCHAR NOT NULL,
  is_active BOOL NOT NULL DEFAULT TRUE,
  last_login TIMESTAMPTZ,
  oauth_provider VARCHAR,
  oauth_sub VARCHAR,
  bu_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT users_role_check CHECK (role IN ('admin','supervisor','analyst','viewer'))
);

CREATE INDEX IF NOT EXISTS idx_users_tenant_id ON users(tenant_id);

-- Connectors
CREATE TABLE IF NOT EXISTS connectors (
  connector_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
  platform VARCHAR NOT NULL,
  display_name VARCHAR,
  credentials JSONB NOT NULL DEFAULT '{}'::jsonb,
  webhook_secret VARCHAR,
  is_active BOOL NOT NULL DEFAULT TRUE,
  last_sync_at TIMESTAMPTZ,
  sync_status VARCHAR,
  settings JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT connectors_platform_check CHECK (platform IN ('aircall','amazon_connect','five9','zendesk','freshdesk','dialpad'))
);

CREATE INDEX IF NOT EXISTS idx_connectors_tenant_id ON connectors(tenant_id);

-- Interactions (normalized interaction facts)
CREATE TABLE IF NOT EXISTS interactions (
  interaction_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
  connector_id UUID NOT NULL REFERENCES connectors(connector_id),
  external_id VARCHAR NOT NULL,
  platform VARCHAR NOT NULL,
  direction VARCHAR NOT NULL,
  channel VARCHAR NOT NULL,
  agent_id VARCHAR,
  agent_name VARCHAR,
  queue_id VARCHAR,
  queue_name VARCHAR,
  team_id VARCHAR,
  team_name VARCHAR,
  started_at TIMESTAMPTZ,
  ended_at TIMESTAMPTZ,
  answered_at TIMESTAMPTZ,
  duration_seconds INT,
  talk_time_seconds INT,
  hold_time_seconds INT,
  queue_time_seconds INT,
  wrap_time_seconds INT,
  ring_time_seconds INT,
  transfer_count INT NOT NULL DEFAULT 0,
  transferred BOOL NOT NULL DEFAULT FALSE,
  abandoned BOOL NOT NULL DEFAULT FALSE,
  voicemail BOOL NOT NULL DEFAULT FALSE,
  recording_url TEXT,
  tags JSONB NOT NULL DEFAULT '{}'::jsonb,
  csat_score FLOAT,
  nps_score INT,
  resolution_status VARCHAR,
  fcr BOOL,
  repeat_contact BOOL,
  raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, external_id, platform),
  CONSTRAINT interactions_direction_check CHECK (direction IN ('inbound','outbound')),
  CONSTRAINT interactions_channel_check CHECK (channel IN ('voice','chat','email','sms'))
);

-- Agents
CREATE TABLE IF NOT EXISTS agents (
  agent_id VARCHAR,
  tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
  connector_id UUID NOT NULL REFERENCES connectors(connector_id),
  external_id VARCHAR NOT NULL,
  bu_id UUID REFERENCES business_units(bu_id),
  name VARCHAR,
  email VARCHAR,
  team_id VARCHAR,
  team_name VARCHAR,
  is_active BOOL NOT NULL DEFAULT TRUE,
  skills JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, external_id, connector_id)
);

CREATE INDEX IF NOT EXISTS idx_agents_tenant ON agents(tenant_id);

-- Queues
CREATE TABLE IF NOT EXISTS queues (
  queue_id VARCHAR,
  tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
  connector_id UUID NOT NULL REFERENCES connectors(connector_id),
  external_id VARCHAR NOT NULL,
  bu_id UUID REFERENCES business_units(bu_id),
  name VARCHAR,
  channel VARCHAR NOT NULL,
  sla_target_seconds INT NOT NULL DEFAULT 20,
  sla_target_percent FLOAT NOT NULL DEFAULT 80.0,
  short_abandon_seconds INT NOT NULL DEFAULT 10,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, external_id, connector_id),
  CONSTRAINT queues_channel_check CHECK (channel IN ('voice','chat','email','sms'))
);

-- Business Units (hierarchy)
CREATE TABLE IF NOT EXISTS business_units (
  bu_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
  name VARCHAR NOT NULL,
  description TEXT,
  parent_bu_id UUID REFERENCES business_units(bu_id),
  is_active BOOL NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_business_units_tenant ON business_units(tenant_id);
CREATE INDEX IF NOT EXISTS idx_business_units_parent ON business_units(tenant_id, parent_bu_id);

CREATE INDEX IF NOT EXISTS idx_agents_bu ON agents(tenant_id, bu_id);
CREATE INDEX IF NOT EXISTS idx_queues_bu ON queues(tenant_id, bu_id);

CREATE INDEX IF NOT EXISTS idx_queues_tenant ON queues(tenant_id);

-- Metrics cache for pre-computed aggregates
CREATE TABLE IF NOT EXISTS metrics_cache (
  cache_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
  metric_key VARCHAR NOT NULL,
  dimensions JSONB NOT NULL DEFAULT '{}'::jsonb,
  value FLOAT NOT NULL,
  computed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, metric_key, dimensions)
);

CREATE INDEX IF NOT EXISTS idx_metrics_cache_tenant_metric_computed ON metrics_cache(tenant_id, metric_key, computed_at);

-- Saved reports (config + schedule)
CREATE TABLE IF NOT EXISTS saved_reports (
  report_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
  owner_id UUID NOT NULL REFERENCES users(user_id),
  name VARCHAR NOT NULL,
  description TEXT,
  config JSONB NOT NULL DEFAULT '{}'::jsonb,
  schedule JSONB NOT NULL DEFAULT '{}'::jsonb,
  last_run_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_saved_reports_tenant ON saved_reports(tenant_id);

-- Saved custom dashboards (real-time display configs)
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

CREATE INDEX IF NOT EXISTS idx_saved_dashboards_tenant ON saved_dashboards(tenant_id);

-- Configuration revision history (reports & dashboards)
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

CREATE INDEX IF NOT EXISTS idx_report_revisions_report ON report_revisions(report_id, version_number DESC);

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

CREATE INDEX IF NOT EXISTS idx_dashboard_revisions_dashboard ON dashboard_revisions(dashboard_id, version_number DESC);

-- AI query log
CREATE TABLE IF NOT EXISTS ai_query_log (
  query_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(tenant_id),
  user_id UUID NOT NULL REFERENCES users(user_id),
  question TEXT NOT NULL,
  context_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
  ai_response TEXT NOT NULL,
  tokens_used INT,
  latency_ms INT,
  rating INT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ai_query_log_rating_check CHECK (rating IS NULL OR (rating >= 1 AND rating <= 5))
);

CREATE INDEX IF NOT EXISTS idx_ai_query_log_tenant ON ai_query_log(tenant_id);

-- Required indexes
CREATE INDEX IF NOT EXISTS idx_interactions_tenant_started_desc
  ON interactions(tenant_id, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_interactions_tenant_agent_started
  ON interactions(tenant_id, agent_id, started_at);

CREATE INDEX IF NOT EXISTS idx_interactions_tenant_queue_started
  ON interactions(tenant_id, queue_id, started_at);

CREATE INDEX IF NOT EXISTS idx_interactions_tenant_channel_started
  ON interactions(tenant_id, channel, started_at);

CREATE INDEX IF NOT EXISTS idx_interactions_tenant_abandoned_started
  ON interactions(tenant_id, abandoned, started_at);

-- Note: metrics_cache index is created above to match requirements.

