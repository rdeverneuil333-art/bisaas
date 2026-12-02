"use client";

import { useEffect, useRef } from "react";
import { useAuthStore } from "@/stores/authStore";
import {
  useRealtimeStore,
  type AgentPresenceRow,
  type HoursBreakdown,
  type HourlyVolumePoint,
  type LiveInteraction,
  type QueueLiveStatus,
  type SlaBands,
  type TeamQueueRow,
} from "@/stores/realtimeStore";
import { useTenantStore } from "@/stores/tenantStore";
import { formatInTenantTimezone } from "@/lib/utils";
import { mapKpisToLiveMetrics, type SnapshotKpis } from "@/lib/realtimeKpis";

type FeedPayload = {
  interaction_id?: string;
  agent_name?: string;
  queue_name?: string;
  channel?: string;
  duration_seconds?: number;
  abandoned?: boolean;
  in_progress?: boolean;
  started_at?: string | null;
};

const WS_BASE = process.env.NEXT_PUBLIC_WS_BASE_URL ?? "ws://localhost:8000/api/v1";

function mapQueueRow(q: Record<string, unknown>): QueueLiveStatus {
  return {
    queue_id: String(q.queue_id ?? ""),
    queue_name: String(q.queue_name ?? q.queue_id ?? ""),
    channel: String(q.channel ?? "voice"),
    waiting: Number(q.waiting ?? 0),
    longest_wait_seconds: Number(q.longest_wait ?? q.longest_wait_seconds ?? 0),
    sla_pct: Number(q.sla_pct ?? 0),
    sla_target_seconds: q.sla_target_seconds != null ? Number(q.sla_target_seconds) : undefined,
    sla_target_percent: q.sla_target_percent != null ? Number(q.sla_target_percent) : undefined,
    short_abandon_seconds:
      q.short_abandon_seconds != null ? Number(q.short_abandon_seconds) : undefined,
    agents_on_call: Number(q.agents_on_call ?? 0),
    ...Object.fromEntries(
      Object.entries(q)
        .filter(([k, v]) => k.startsWith("sla_pct__") && v != null)
        .map(([k, v]) => [k, Number(v)])
    ),
  };
}

function mapFeedRow(row: FeedPayload, timezone: string): LiveInteraction {
  const inProgress = Boolean(row.in_progress) && !row.abandoned;
  return {
    id: String(row.interaction_id ?? crypto.randomUUID()),
    time:
      row.started_at && !Number.isNaN(new Date(row.started_at).getTime())
        ? formatInTenantTimezone(row.started_at, timezone, "HH:mm:ss")
        : "—",
    agent_name: row.agent_name ?? "Unknown",
    queue: row.queue_name ?? "—",
    duration_seconds: Number(row.duration_seconds ?? 0),
    status: inProgress ? "In Progress" : row.abandoned ? "Abandoned" : "Completed",
  };
}

export function useRealtimeDashboard() {
  const token = useAuthStore((s) => s.accessToken);
  const timezone = useTenantStore((s) => s.tenant?.timezone ?? "UTC");
  const setLiveMetrics = useRealtimeStore((s) => s.setLiveMetrics);
  const updateMetric = useRealtimeStore((s) => s.updateMetric);
  const setConnectionStatus = useRealtimeStore((s) => s.setConnectionStatus);
  const prependInteraction = useRealtimeStore((s) => s.prependInteraction);
  const setQueueStatuses = useRealtimeStore((s) => s.setQueueStatuses);
  const reconnectAttempt = useRef(0);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!token) return;

    let cancelled = false;
    let reconnectTimer: ReturnType<typeof setTimeout>;

    const applySnapshot = (payload: Record<string, unknown>) => {
      const kpis = payload.kpis as SnapshotKpis | undefined;
      if (kpis) {
        setLiveMetrics(mapKpisToLiveMetrics(kpis));
      }
      if (Array.isArray(payload.queues)) {
        setQueueStatuses((payload.queues as Record<string, unknown>[]).map(mapQueueRow));
      }
      if (Array.isArray(payload.feed)) {
        const feed = (payload.feed as FeedPayload[]).map((row) => mapFeedRow(row, timezone));
        useRealtimeStore.setState({ liveFeed: feed });
      }
      useRealtimeStore.setState({
        agentsPresence: Array.isArray(payload.agents_presence)
          ? (payload.agents_presence as AgentPresenceRow[])
          : [],
        teamQueueBreakdown: Array.isArray(payload.team_queue_breakdown)
          ? (payload.team_queue_breakdown as TeamQueueRow[])
          : [],
        hourlyVolume: Array.isArray(payload.hourly_volume)
          ? (payload.hourly_volume as HourlyVolumePoint[])
          : useRealtimeStore.getState().hourlyVolume,
        hoursBreakdown: (payload.hours_breakdown as HoursBreakdown | null) ?? null,
        slaBands: (payload.sla_bands as SlaBands | null) ?? null,
        snapshotAt: typeof payload.snapshot_at === "string" ? payload.snapshot_at : null,
      });
    };

    const connect = () => {
      if (cancelled) return;
      setConnectionStatus(reconnectAttempt.current > 0 ? "reconnecting" : "offline");
      const ws = new WebSocket(`${WS_BASE}/ws/live?token=${encodeURIComponent(token)}`);
      wsRef.current = ws;

      ws.onopen = () => {
        reconnectAttempt.current = 0;
        setConnectionStatus("connected");
      };

      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data as string) as {
            type: string;
            payload?: Record<string, unknown>;
          };
          const payload = msg.payload ?? {};

          if (msg.type === "snapshot") {
            applySnapshot(payload);
          } else if (msg.type === "kpi_update") {
            const kpis = payload.kpis as SnapshotKpis | undefined;
            if (kpis) {
              setLiveMetrics(mapKpisToLiveMetrics(kpis));
            } else if (typeof payload.key === "string") {
              updateMetric(payload.key, Number(payload.value ?? 0));
            }
          } else if (msg.type === "new_interaction") {
            // Legacy event — snapshot is authoritative; dedupe if received.
            prependInteraction(mapFeedRow(payload as FeedPayload, timezone));
          }
        } catch {
          /* ignore malformed */
        }
      };

      ws.onclose = () => {
        if (cancelled) return;
        setConnectionStatus("reconnecting");
        const delay = Math.min(30000, 1000 * 2 ** reconnectAttempt.current);
        reconnectAttempt.current += 1;
        reconnectTimer = setTimeout(connect, delay);
      };

      ws.onerror = () => ws.close();
    };

    connect();
    return () => {
      cancelled = true;
      clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, [
    token,
    timezone,
    setLiveMetrics,
    updateMetric,
    setConnectionStatus,
    prependInteraction,
    setQueueStatuses,
  ]);
}
