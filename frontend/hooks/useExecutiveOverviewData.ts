"use client";

import { useMemo } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { apiClient } from "@/services/apiClient";
import { buildFilterParams } from "@/hooks/useMetrics";
import { useUiStore, type GlobalFilters } from "@/stores/uiStore";
import { percentChange, previousPeriodRange } from "@/lib/periodCompare";
import { useServiceLevelMethod } from "@/hooks/useServiceLevelMethod";

function sparklineRange(): { from: string; to: string } {
  const to = new Date();
  const from = new Date();
  from.setDate(from.getDate() - 7);
  return { from: from.toISOString(), to: to.toISOString() };
}

export function useExecutiveOverviewData(effectiveFilters: GlobalFilters) {
  const dateRange = useUiStore((s) => s.dateRange);
  const prev = useMemo(() => previousPeriodRange(dateRange.from, dateRange.to), [dateRange]);
  const sparkRange = useMemo(() => sparklineRange(), []);
  const { method: slMethod } = useServiceLevelMethod();

  const current = useQuery({
    queryKey: ["metrics-summary", dateRange, effectiveFilters, slMethod],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/summary", {
        params: { ...buildFilterParams(dateRange, effectiveFilters), service_level_method: slMethod },
      });
      return data.kpis as Record<string, number | { value?: number }>;
    },
    refetchInterval: 5 * 60 * 1000,
  });

  const previous = useQuery({
    queryKey: ["metrics-summary-previous", prev, effectiveFilters, slMethod],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/summary", {
        params: { ...buildFilterParams(prev, effectiveFilters), service_level_method: slMethod },
      });
      return data.kpis as Record<string, number | { value?: number }>;
    },
    refetchInterval: 5 * 60 * 1000,
  });

  const volume = useQuery({
    queryKey: ["metrics-trend-volume", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/trend", {
        params: { ...buildFilterParams(dateRange, effectiveFilters), metric: "volume", interval: "day" },
      });
      if (!Array.isArray(data)) throw new Error("Invalid volume trend response");
      return data as { timestamp: string; value: number; series?: string }[];
    },
    refetchInterval: 5 * 60 * 1000,
  });

  const buckets = useQuery({
    queryKey: ["handle-distribution", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/handle-time-distribution", {
        params: buildFilterParams(dateRange, effectiveFilters),
      });
      if (!Array.isArray(data)) throw new Error("Invalid handle time distribution response");
      return data as { label: string; value: number }[];
    },
    refetchInterval: 5 * 60 * 1000,
  });

  const agents = useQuery({
    queryKey: ["agents-performance", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/agents", {
        params: buildFilterParams(dateRange, effectiveFilters),
      });
      if (!Array.isArray(data)) throw new Error("Invalid agents response");
      return data.slice(0, 10);
    },
    refetchInterval: 5 * 60 * 1000,
  });

  const metrics = ["volume", "abandon_rate", "aht", "sla", "csat", "fcr"] as const;
  const sparkQueries = useQueries({
    queries: metrics.map((metric) => ({
      queryKey: ["kpi-sparklines", metric, sparkRange, effectiveFilters, metric === "sla" ? slMethod : null],
      queryFn: async () => {
        const { data } = await apiClient.get("/metrics/trend", {
          params: {
            ...buildFilterParams(sparkRange, effectiveFilters),
            metric,
            interval: "day",
            ...(metric === "sla" ? { service_level_method: slMethod } : {}),
          },
        });
        return Array.isArray(data)
          ? (data as { value: number }[]).map((p) => ({ value: p.value }))
          : [];
      },
      staleTime: 5 * 60 * 1000,
    })),
  });

  const sparklines = useMemo(
    () => ({
      total_interactions: sparkQueries[0].data ?? [],
      abandon_rate: sparkQueries[1].data ?? [],
      avg_handle_time: sparkQueries[2].data ?? [],
      service_level: sparkQueries[3].data ?? [],
      csat_avg: sparkQueries[4].data ?? [],
      fcr_rate: sparkQueries[5].data ?? [],
      isLoading: sparkQueries.some((q) => q.isLoading),
    }),
    [sparkQueries]
  );

  return {
    current,
    previous: { data: previous.data, isLoading: previous.isLoading },
    compareLoading: current.isLoading || previous.isLoading,
    volume,
    buckets,
    agents,
    sparklines,
  };
}

export { percentChange };