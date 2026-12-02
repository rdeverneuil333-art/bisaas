"use client";

import { create } from "zustand";

export type AgentPresenceRow = {
  agent_id: string;
  name: string;
  team_name: string;
  status: "available" | "on_call" | "acw" | "offline";
};

export type TeamQueueRow = {
  team_name: string;
  queued: number;
  bridged: number;
};

export type HourlyVolumePoint = {
  hour: number;
  label: string;
  count: number;
};

export type HoursBreakdown = {
  business_hours: number;
  outside_hours: number;
  weekend: number;
  business_hours_pct: number;
  outside_hours_pct: number;
  weekend_pct: number;
  business_hours_start: number;
  business_hours_end: number;
};

export type SlaBands = {
  met: { count: number; percent: number };
  borderline: { count: number; percent: number };
  missed: { count: number; percent: number };
  target_seconds: number;
  target_percent: number;
  borderline_cap_seconds?: number;
};

export type LiveMetrics = Record<string, number | string | null>;
export type LiveInteraction = {
  id: string;
  time: string;
  agent_name: string;
  queue: string;
  duration_seconds: number;
  status: "Completed" | "Abandoned" | "In Progress";
};
export type QueueLiveStatus = {
  queue_id: string;
  queue_name: string;
  channel: string;
  waiting: number;
  longest_wait_seconds: number;
  sla_pct: number;
  sla_target_seconds?: number;
  sla_target_percent?: number;
  short_abandon_seconds?: number;
  agents_on_call: number;
  /** sla_pct__<method>: the queue's Service Level for each calculation. */
  [key: `sla_pct__${string}`]: number | undefined;
};

export type ConnectionStatus = "connected" | "reconnecting" | "offline";

type RealtimeState = {
  liveMetrics: LiveMetrics;
  connectionStatus: ConnectionStatus;
  liveFeed: LiveInteraction[];
  queueStatuses: QueueLiveStatus[];
  agentsPresence: AgentPresenceRow[];
  teamQueueBreakdown: TeamQueueRow[];
  hourlyVolume: HourlyVolumePoint[];
  hoursBreakdown: HoursBreakdown | null;
  slaBands: SlaBands | null;
  snapshotAt: string | null;
  setLiveMetrics: (m: LiveMetrics) => void;
  updateMetric: (key: string, value: number | string | null) => void;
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
    calls_offered: 0,
    calls_answered: 0,
    short_abandoned: 0,
    true_abandoned: 0,
    calls_abandoned: 0,
    true_abandon_rate: 0,
    avg_speed_of_answer: 0,
    max_abandon_wait: null,
    service_level_realtime: 0,
    answered_within_service_level: 0,
    agents_occupied_approx: 0,
    agents_in_acw_approx: 0,
    realtime_sla_seconds: 20,
    realtime_sla_percent: 80,
    short_abandon_threshold: 10,
    queued_now: 0,
    agents_enabled: 0,
  },
  connectionStatus: "offline",
  liveFeed: [],
  queueStatuses: [],
  agentsPresence: [],
  teamQueueBreakdown: [],
  hourlyVolume: Array.from({ length: 24 }, (_, h) => ({
    hour: h,
    label: `${String(h).padStart(2, "0")}:00`,
    count: 0,
  })),
  hoursBreakdown: null,
  slaBands: null,
  snapshotAt: null,
  setLiveMetrics: (liveMetrics) => set({ liveMetrics }),
  updateMetric: (key, value) =>
    set({ liveMetrics: { ...get().liveMetrics, [key]: value } }),
  setConnectionStatus: (connectionStatus) => set({ connectionStatus }),
  prependInteraction: (interaction) =>
    set((state) => {
      const withoutDup = state.liveFeed.filter((row) => row.id !== interaction.id);
      return { liveFeed: [interaction, ...withoutDup].slice(0, 20) };
    }),
  setQueueStatuses: (queueStatuses) => set({ queueStatuses }),
  updateQueueStatus: (queueId, patch) =>
    set({
      queueStatuses: get().queueStatuses.map((q) =>
        q.queue_id === queueId ? { ...q, ...patch } : q
      ),
    }),
}));
