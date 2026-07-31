"use client";

import { create } from "zustand";

export type TenantInfo = { tenant_id: string; name: string; slug?: string; timezone: string };
export type ConnectorInfo = {
  connector_id: string;
  platform: string;
  display_name?: string;
  is_active: boolean;
  sync_status?: string;
  last_sync_at?: string;
};
export type AgentInfo = { agent_id: string; name?: string; team_name?: string };
export type QueueInfo = {
  queue_id: string;
  name?: string;
  channel: string;
  sla_target_seconds?: number;
  sla_target_percent?: number;
  short_abandon_seconds?: number;
};

type TenantState = {
  tenant: TenantInfo | null;
  connectors: ConnectorInfo[];
  agents: AgentInfo[];
  queues: QueueInfo[];
  setTenant: (t: TenantInfo | null) => void;
  setConnectors: (c: ConnectorInfo[]) => void;
  setAgents: (a: AgentInfo[]) => void;
  setQueues: (q: QueueInfo[]) => void;
  hasActiveConnectors: () => boolean;
};

export const useTenantStore = create<TenantState>((set, get) => ({
  tenant: null,
  connectors: [],
  agents: [],
  queues: [],
  setTenant: (tenant) => set({ tenant }),
  setConnectors: (connectors) => set({ connectors }),
  setAgents: (agents) => set({ agents }),
  setQueues: (queues) => set({ queues }),
  hasActiveConnectors: () => get().connectors.some((c) => c.is_active),
}));
