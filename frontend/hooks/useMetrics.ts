"use client";

import { useEffect, useMemo } from "react";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/services/apiClient";
import { useUiStore, type GlobalFilters } from "@/stores/uiStore";
import { percentChange, previousPeriodRange } from "@/lib/periodCompare";

export function buildFilterParams(
  dateRange: { from: string; to: string },
  selectedFilters: GlobalFilters
) {
  return {
    date_from: dateRange.from,
    date_to: dateRange.to,
    agent_ids: selectedFilters.agentIds.length ? selectedFilters.agentIds : undefined,
    queue_ids: selectedFilters.queueIds.length ? selectedFilters.queueIds : undefined,
    channels: selectedFilters.channels.length ? selectedFilters.channels : undefined,
    connector_ids: selectedFilters.connectorIds.length ? selectedFilters.connectorIds : undefined,
  };
}

export function useMetricsQueryInvalidation() {
  const filters = useUiStore((s) => s.selectedFilters);
  const dateRange = useUiStore((s) => s.dateRange);
  const qc = useQueryClient();

  useEffect(() => {
    void qc.invalidateQueries({ queryKey: ["metrics-summary"] });
    void qc.invalidateQueries({ queryKey: ["metrics-trend-volume"] });
    void qc.invalidateQueries({ queryKey: ["handle-distribution"] });
    void qc.invalidateQueries({ queryKey: ["agents-performance"] });
    void qc.invalidateQueries({ queryKey: ["queues-metrics"] });
    void qc.invalidateQueries({ queryKey: ["agent-aht-trend"] });
    void qc.invalidateQueries({ queryKey: ["agent-csat-trend"] });
    void qc.invalidateQueries({ queryKey: ["metrics-cx"] });
    void qc.invalidateQueries({ queryKey: ["metrics-fcr-trend"] });
    void qc.invalidateQueries({ queryKey: ["metrics-repeat-contact-trend"] });
    void qc.invalidateQueries({ queryKey: ["metrics-csat-trend"] });
    void qc.invalidateQueries({ queryKey: ["cx-surveys"] });
    void qc.invalidateQueries({ queryKey: ["cx-repeat-contacts"] });
    void qc.invalidateQueries({ queryKey: ["metrics-summary-previous"] });
    void qc.invalidateQueries({ queryKey: ["kpi-sparklines"] });
    void qc.invalidateQueries({ queryKey: ["queue-sla-trends"] });
    void qc.invalidateQueries({ queryKey: ["queue-volume-hourly"] });
  }, [filters, dateRange, qc]);
}

function sparklineRange(): { from: string; to: string } {
  const to = new Date();
  const from = new Date();
  from.setDate(from.getDate() - 7);
  return { from: from.toISOString(), to: to.toISOString() };
}

export function useMetricTrend(
  metric: "volume" | "aht" | "abandon_rate" | "sla" | "csat" | "fcr" | "repeat_contact",
  interval: "hour" | "day" | "week" = "day",
  extra?: { dateRange?: { from: string; to: string }; queueIds?: string[] }
) {
  const storeDateRange = useUiStore((s) => s.dateRange);
  const dateRange = extra?.dateRange ?? storeDateRange;
  const filters = useUiStore((s) => s.selectedFilters);
  const queueIds = extra?.queueIds;
  return useQuery({
    queryKey: ["metric-trend", metric, interval, dateRange, filters, queueIds],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/trend", {
        params: {
          ...buildFilterParams(dateRange, filters),
          metric,
          interval,
          queue_ids: queueIds?.length ? queueIds : undefined,
        },
      });
      if (!Array.isArray(data)) throw new Error(`Invalid ${metric} trend response`);
      return data as { timestamp: string; value: number; series?: string }[];
    },
    refetchInterval: 5 * 60 * 1000,
  });
}

export function useMetricsSummaryCompare() {
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);
  const prev = useMemo(() => previousPeriodRange(dateRange.from, dateRange.to), [dateRange]);

  const current = useMetricsSummary();
  const previous = useQuery({
    queryKey: ["metrics-summary-previous", prev, filters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/summary", {
        params: buildFilterParams(prev, filters),
      });
      return data.kpis as Record<string, number | { value?: number }>;
    },
    refetchInterval: 5 * 60 * 1000,
  });

  return { current, previous, isLoading: current.isLoading || previous.isLoading };
}

export function useKpiSparklines() {
  const filters = useUiStore((s) => s.selectedFilters);
  const range = useMemo(() => sparklineRange(), []);

  const metrics = ["volume", "abandon_rate", "aht", "sla", "csat", "fcr"] as const;
  const queries = useQueries({
    queries: metrics.map((metric) => ({
      queryKey: ["kpi-sparklines", metric, range, filters],
      queryFn: async () => {
        const { data } = await apiClient.get("/metrics/trend", {
          params: {
            ...buildFilterParams(range, filters),
            metric,
            interval: "day",
          },
        });
        return Array.isArray(data)
          ? (data as { value: number }[]).map((p) => ({ value: p.value }))
          : [];
      },
      staleTime: 5 * 60 * 1000,
    })),
  });

  return useMemo(
    () => ({
      total_interactions: queries[0].data ?? [],
      abandon_rate: queries[1].data ?? [],
      avg_handle_time: queries[2].data ?? [],
      service_level: queries[3].data ?? [],
      csat_avg: queries[4].data ?? [],
      fcr_rate: queries[5].data ?? [],
      isLoading: queries.some((q) => q.isLoading),
    }),
    [queries]
  );
}

export function useQueueSlaTrends(
  queues: { queue_id: string; queue_name: string; calls_offered?: number }[]
) {
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);

  const sortedQueues = useMemo(() => {
    const copy = [...queues];
    copy.sort((a, b) => (b.calls_offered ?? 0) - (a.calls_offered ?? 0));
    if (copy.length > 8) {
      return copy.slice(0, 10);
    }
    return copy;
  }, [queues]);

  const showVolumeNote = queues.length > 8;

  const queries = useQueries({
    queries: sortedQueues.map((q) => ({
      queryKey: ["queue-sla-trends", q.queue_id, dateRange, filters],
      queryFn: async () => {
        const { data } = await apiClient.get("/metrics/trend", {
          params: {
            ...buildFilterParams(dateRange, filters),
            metric: "sla",
            interval: "day",
            queue_ids: [q.queue_id],
          },
        });
        const points = Array.isArray(data) ? data : [];
        return points.map((p: { timestamp: string; value: number }) => ({
          timestamp: p.timestamp,
          value: p.value,
          series: q.queue_name,
        }));
      },
    })),
  });

  const data = useMemo(() => queries.flatMap((q) => q.data ?? []), [queries]);
  return {
    data,
    isLoading: queries.some((q) => q.isLoading),
    isError: queries.some((q) => q.isError),
    showVolumeNote,
  };
}

export function useCxMetrics() {
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);
  return useQuery({
    queryKey: ["metrics-cx", dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/cx", {
        params: buildFilterParams(dateRange, filters),
      });
      return data as {
        csat_avg: number;
        nps_score: number;
        fcr_rate: number;
        survey_response_rate: number;
        repeat_contact_count: number;
        repeat_contact_rate: number;
        repeat_by_queue: { label: string; count: number; rate: number }[];
        repeat_by_channel: { label: string; count: number; rate: number }[];
        csat_distribution: { label: string; value: number }[];
        nps_breakdown: {
          promoter_pct: number;
          neutral_pct: number;
          detractor_pct: number;
          promoter_count?: number;
          passive_count?: number;
          detractor_count?: number;
        };
      };
    },
    refetchInterval: 5 * 60 * 1000,
  });
}

export function useFcrTrend() {
  return useMetricTrend("fcr", "day");
}

export function useRepeatContactTrend() {
  return useMetricTrend("repeat_contact", "day");
}

export function useMetricsSummary() {
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);
  return useQuery({
    queryKey: ["metrics-summary", dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/summary", {
        params: buildFilterParams(dateRange, filters),
      });
      return data.kpis as Record<string, number | { value?: number }>;
    },
    refetchInterval: 5 * 60 * 1000,
  });
}

export function useVolumeTrend() {
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);
  return useQuery({
    queryKey: ["metrics-trend-volume", dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/trend", {
        params: { ...buildFilterParams(dateRange, filters), metric: "volume", interval: "day" },
      });
      if (!Array.isArray(data)) {
        throw new Error("Invalid volume trend response");
      }
      return data as { timestamp: string; value: number; series?: string }[];
    },
    refetchInterval: 5 * 60 * 1000,
  });
}

export function useHandleTimeDistribution() {
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);
  return useQuery({
    queryKey: ["handle-distribution", dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/handle-time-distribution", {
        params: buildFilterParams(dateRange, filters),
      });
      if (!Array.isArray(data)) {
        throw new Error("Invalid handle time distribution response");
      }
      return data as { label: string; value: number }[];
    },
    refetchInterval: 5 * 60 * 1000,
  });
}

export function useTopAgents() {
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);
  return useQuery({
    queryKey: ["agents-performance", dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/agents", {
        params: buildFilterParams(dateRange, filters),
      });
      if (!Array.isArray(data)) {
        throw new Error("Invalid agents response");
      }
      return data.slice(0, 10);
    },
    refetchInterval: 5 * 60 * 1000,
  });
}
