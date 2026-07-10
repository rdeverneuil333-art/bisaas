"use client";

import { useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { KPICard } from "@/components/widgets/KPICard";
import { LineChart } from "@/components/charts/LineChart";
import { BarChart } from "@/components/charts/BarChart";
import { HeatmapChart } from "@/components/charts/HeatmapChart";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { useUiStore } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";
import { buildFilterParams, useQueueSlaTrends } from "@/hooks/useMetrics";

type TrendPoint = { timestamp: string; value: number; series?: string };

export default function QueuesPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);

  const {
    data: queues,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["queues-metrics", dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/queues", {
        params: buildFilterParams(dateRange, filters),
      });
      if (!Array.isArray(data)) throw new Error("Invalid queues response");
      return data as Record<string, unknown>[];
    },
  });

  const queueList = useMemo(
    () =>
      (queues ?? []).map((q) => ({
        queue_id: String(q.queue_id ?? ""),
        queue_name: String(q.queue_name ?? q.queue_id ?? "Queue"),
        calls_offered: Number(q.calls_offered ?? 0),
      })),
    [queues]
  );

  const slaTrend = useQueueSlaTrends(queueList);

  const {
    data: volumeByQueue,
    isLoading: volLoading,
    isError: volError,
    refetch: refetchVol,
  } = useQuery({
    queryKey: ["queue-volume-30min", dateRange, filters, queueList],
    enabled: queueList.length > 0,
    queryFn: async () => {
      try {
        const { data } = await apiClient.get<TrendPoint[]>("/metrics/trend", {
          params: {
            ...buildFilterParams(dateRange, filters),
            metric: "volume",
            group_by: "queue",
            interval: "30min",
          },
        });
        if (Array.isArray(data) && data.length > 0) {
          return data;
        }
      } catch {
        /* fall back to per-queue hourly trends */
      }
      if (queueList.length === 0) return [];
      const results = await Promise.all(
        queueList.map(async (q) => {
          const { data } = await apiClient.get<TrendPoint[]>("/metrics/trend", {
            params: {
              ...buildFilterParams(dateRange, filters),
              metric: "volume",
              interval: "hour",
              queue_ids: [q.queue_id],
            },
          });
          return (data ?? []).map((p) => ({ ...p, series: q.queue_name }));
        })
      );
      return results.flat();
    },
  });

  const {
    data: heatmap,
    isLoading: heatmapLoading,
    isError: heatmapError,
    refetch: refetchHeatmap,
  } = useQuery({
    queryKey: ["queues-heatmap", dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/heatmap", {
        params: { ...buildFilterParams(dateRange, filters), metric: "abandon_rate" },
      });
      if (!Array.isArray(data)) throw new Error("Invalid heatmap response");
      return data;
    },
  });

  useEffect(() => setPageTitle("Queue Performance"), [setPageTitle]);

  const subtitle = `${new Date(dateRange.from).toLocaleDateString()} – ${new Date(dateRange.to).toLocaleDateString()}`;

  if (isError) {
    return (
      <ErrorCard
        message={error instanceof Error ? error.message : "Could not load queue metrics."}
        onRetry={() => void refetch()}
      />
    );
  }

  if (!isLoading && (queues ?? []).length === 0) {
    return <EmptyState title="No queue data" description="No calls were offered to queues in this period." />;
  }

  const volumeBar = (volumeByQueue ?? []).map((p) => ({
    timestamp: p.timestamp,
    label: new Date(p.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    value: p.value,
    series: p.series ?? "Unknown",
  }));

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {(queues ?? []).map((q: Record<string, unknown>) => (
          <div
            key={String(q.queue_id ?? q.queue_name)}
            className="rounded-lg border p-4"
            aria-label={`Queue metrics for ${String(q.queue_name ?? q.queue_id)}`}
          >
            <h3 className="mb-3 font-semibold">{String(q.queue_name ?? q.queue_id)}</h3>
            <div className="grid grid-cols-2 gap-2">
              <KPICard title="Offered" value={Number(q.calls_offered ?? 0)} loading={isLoading} />
              <KPICard title="Answered" value={Number(q.calls_answered ?? 0)} loading={isLoading} />
              <KPICard title="Abandoned" value={Number(q.calls_abandoned ?? 0)} loading={isLoading} />
              <KPICard
                title="SLA%"
                value={Number(q.service_level ?? 0)}
                unit="percent"
                threshold={{ good: 80, warn: 70, higherIsBetter: true }}
                loading={isLoading}
              />
              <KPICard title="ASA" value={Number(q.avg_speed_of_answer ?? 0)} unit="seconds" loading={isLoading} />
              <KPICard title="AHT" value={Number(q.avg_handle_time ?? 0)} unit="seconds" loading={isLoading} />
            </div>
          </div>
        ))}
      </div>
      {slaTrend.isError ? (
        <ErrorCard message="Could not load SLA trend." onRetry={() => window.location.reload()} />
      ) : (
        <LineChart
          title="SLA Trend"
          subtitle={subtitle}
          data={slaTrend.data}
          loading={slaTrend.isLoading}
          showLegend
        />
      )}
      {slaTrend.showVolumeNote ? (
        <p className="text-sm text-slate-500">Showing top 10 queues by call volume</p>
      ) : null}
      {volError ? (
        <ErrorCard message="Could not load volume by interval." onRetry={() => void refetchVol()} />
      ) : (
        <BarChart
          title="Volume by Interval"
          subtitle={subtitle}
          data={volumeBar}
          loading={volLoading}
          stacked
        />
      )}
      {heatmapError ? (
        <ErrorCard message="Could not load abandon rate heatmap." onRetry={() => void refetchHeatmap()} />
      ) : (
        <HeatmapChart
          title="Abandon Rate Heatmap"
          subtitle={subtitle}
          data={heatmap ?? []}

          colorScale={["#dcfce7", "#fef3c7", "#fee2e2"]}
        />
      )}
    </div>
  );
}
