"use client";

import { create } from "zustand";

export type LiveMetrics = Record<string, number | string>;
export type LiveInteraction = {
  id: string;
  time: string;
  agent_name: string;
  queue: string;
  duration_seconds: number;
  status: "Completed" | "Abandoned";
};
export type QueueLiveStatus = {
  queue_id: string;
  queue_name: string;
  channel: string;
  waiting: number;
  longest_wait_seconds: number;
  sla_pct: number;
  agents_on_call: number;
};

export type ConnectionStatus = "connected" | "reconnecting" | "offline";

type RealtimeState = {
  liveMetrics: LiveMetrics;
  activeAlerts: unknown[];
  connectionStatus: ConnectionStatus;
  liveFeed: LiveInteraction[];
  queueStatuses: QueueLiveStatus[];
  setLiveMetrics: (m: LiveMetrics) => void;
  updateMetric: (key: string, value: number | string) => void;
  setConnectionStatus: (s: ConnectionStatus) => void;
  prependInteraction: (i: LiveInteraction) => void;
  setQueueStatuses: (q: QueueLiveStatus[]) => void;
  updateQueueStatus: (queueId: string, patch: Partial<QueueLiveStatus>) => void;
};

export const useRealtimeStore = create<RealtimeState>((set, get) => ({
  liveMetrics: {
    calls_today: 0,
    calls_active: 0,
    abandon_rate_today: 0,
    avg_handle_time_today: 0,
    sla_today: 0,
    agents_available: 0,
  },
  activeAlerts: [],
  connectionStatus: "offline",
  liveFeed: [],
  queueStatuses: [],
  setLiveMetrics: (liveMetrics) => set({ liveMetrics }),
  updateMetric: (key, value) =>
    set({ liveMetrics: { ...get().liveMetrics, [key]: value } }),
  setConnectionStatus: (connectionStatus) => set({ connectionStatus }),
  prependInteraction: (interaction) =>
    set({ liveFeed: [interaction, ...get().liveFeed].slice(0, 20) }),
  setQueueStatuses: (queueStatuses) => set({ queueStatuses }),
  updateQueueStatus: (queueId, patch) =>
    set({
      queueStatuses: get().queueStatuses.map((q) =>
        q.queue_id === queueId ? { ...q, ...patch } : q
      ),
    }),
}));
