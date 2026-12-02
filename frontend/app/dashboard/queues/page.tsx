"use client";

import { useEffect, useMemo } from "react";
import { useServiceLevelMethod } from "@/hooks/useServiceLevelMethod";
import { ServiceLevelMethodSelect } from "@/components/metrics/ServiceLevelMethodSelect";
import { useQuery, useQueries } from "@tanstack/react-query";
import { ListOrdered, Plug, Radio } from "lucide-react";
import { KPICard } from "@/components/widgets/KPICard";
import { LineChart } from "@/components/charts/LineChart";
import { BarChart } from "@/components/charts/BarChart";
import { HeatmapChart } from "@/components/charts/HeatmapChart";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { SlicerBar } from "@/components/slicers/SlicerBar";
import { useUiStore } from "@/stores/uiStore";
import { useTenantStore } from "@/stores/tenantStore";
import { apiClient } from "@/services/apiClient";
import { buildFilterParams } from "@/hooks/useMetrics";
import { usePageSlicers } from "@/hooks/usePageSlicers";
import { CHANNEL_OPTIONS, mergeSlicerWithGlobalFilters } from "@/lib/slicerFilters";
import {
  formatVolumeIntervalLabel,
  volumeChartHeight,
  volumeChartMaxLabels,
  volumeIntervalForRange,
} from "@/lib/chartIntervalLabels";
import { toBarChartRows } from "@/components/charts/chart-data-utils";
import {
  ABANDON_RATE_HEATMAP_COLORS,
  getAbandonRateHeatmapLevel,
} from "@/lib/abandonRateHeatmapScale";

type TrendPoint = { timestamp: string; value: number; series?: string };

const SLICER_KEYS = ["queue_ids", "channels", "connector_ids"] as const;

const INBOUND_VOLUME_HEATMAP_COLORS = [
  "#eff6ff",
  "#bfdbfe",
  "#60a5fa",
  "#2563eb",
  "#1e3a8a",
] as const;

export default function QueuesPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const globalFilters = useUiStore((s) => s.selectedFilters);
  const connectors = useTenantStore((s) => s.connectors);
  const tenantQueues = useTenantStore((s) => s.queues);

  const { values, setSlicerValue, clearAll, hasActiveSlicers } = usePageSlicers([
    ...SLICER_KEYS,
  ]);

  const slicerParams = useMemo(() => {
    const out: Record<string, string[] | undefined> = {};
    for (const key of SLICER_KEYS) {
      const selected = values[key];
      out[key] = selected?.length ? selected : undefined;
    }
    return out;
  }, [values]);

  const effectiveFilters = useMemo(
    () => mergeSlicerWithGlobalFilters(globalFilters, slicerParams),
    [globalFilters, slicerParams]
  );

  const { method: slMethod } = useServiceLevelMethod();
  const apiParams = useMemo(
    () => ({ ...buildFilterParams(dateRange, effectiveFilters), service_level_method: slMethod }),
    [dateRange, effectiveFilters, slMethod]
  );

  const volumeInterval = useMemo(
    () => volumeIntervalForRange(dateRange.from, dateRange.to),
    [dateRange.from, dateRange.to]
  );

  const {
    data: queues,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["queues-metrics", dateRange, effectiveFilters, slMethod],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/queues", { params: apiParams });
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

  const sortedQueues = useMemo(() => {
    const copy = [...queueList];
    copy.sort((a, b) => (b.calls_offered ?? 0) - (a.calls_offered ?? 0));
    return copy.length > 8 ? copy.slice(0, 10) : copy;
  }, [queueList]);

  const slaQueries = useQueries({
    queries: sortedQueues.map((q) => ({
      queryKey: ["queue-sla-trends", q.queue_id, dateRange, effectiveFilters, slMethod],
      queryFn: async () => {
        const { data } = await apiClient.get("/metrics/trend", {
          params: {
            ...apiParams,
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
      enabled: queueList.length > 0,
    })),
  });

  const slaTrendData = useMemo(() => slaQueries.flatMap((q) => q.data ?? []), [slaQueries]);
  const slaTrendLoading = slaQueries.some((q) => q.isLoading);
  const slaTrendError = slaQueries.some((q) => q.isError);
  const showVolumeNote = queueList.length > 8;

  const {
    data: volumeByQueue,
    isLoading: volLoading,
    isError: volError,
    refetch: refetchVol,
  } = useQuery({
    queryKey: ["queue-volume-interval", dateRange, effectiveFilters, volumeInterval, queueList],
    enabled: queueList.length > 0,
    queryFn: async () => {
      const results = await Promise.all(
        queueList.map(async (q) => {
          const { data } = await apiClient.get<TrendPoint[]>("/metrics/trend", {
            params: {
              ...apiParams,
              metric: "volume",
              interval: volumeInterval,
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
    data: abandonHeatmap,
    isLoading: abandonHeatmapLoading,
    isError: abandonHeatmapError,
    refetch: refetchAbandonHeatmap,
  } = useQuery({
    queryKey: ["queues-abandon-heatmap", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/heatmap", {
        params: { ...apiParams, metric: "abandon_rate" },
      });
      if (!Array.isArray(data)) throw new Error("Invalid heatmap response");
      return data;
    },
  });

  const {
    data: inboundVolumeHeatmap,
    isLoading: inboundHeatmapLoading,
    isError: inboundHeatmapError,
    refetch: refetchInboundHeatmap,
  } = useQuery({
    queryKey: ["queues-inbound-volume-heatmap", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/heatmap", {
        params: { ...apiParams, metric: "volume", direction: "inbound" },
      });
      if (!Array.isArray(data)) throw new Error("Invalid heatmap response");
      return data;
    },
  });

  useEffect(() => setPageTitle("Queue Performance"), [setPageTitle]);

  const subtitle = `${new Date(dateRange.from).toLocaleDateString()} – ${new Date(dateRange.to).toLocaleDateString()}`;

  const queueFilterOptions = useMemo(() => {
    if (tenantQueues.length > 0) {
      return tenantQueues.map((q) => ({
        value: q.queue_id,
        label: q.name ?? q.queue_id,
      }));
    }
    return queueList.map((q) => ({
      value: q.queue_id,
      label: q.queue_name,
    }));
  }, [queueList, tenantQueues]);

  const slicerConfigs = useMemo(
    () => [
      {
        key: "queue_ids",
        label: "Inbound Queue",
        type: "multi-select" as const,
        icon: <ListOrdered className="h-3.5 w-3.5" />,
        options: queueFilterOptions,
      },
      {
        key: "channels",
        label: "Channel",
        type: "single-select" as const,
        icon: <Radio className="h-3.5 w-3.5" />,
        options: [...CHANNEL_OPTIONS],
      },
      {
        key: "connector_ids",
        label: "Connector",
        type: "multi-select" as const,
        icon: <Plug className="h-3.5 w-3.5" />,
        options: connectors.map((c) => ({
          value: c.connector_id,
          label: c.display_name ?? c.platform,
        })),
      },
    ],
    [connectors, queueFilterOptions]
  );

  const volumeBar = useMemo(
    () =>
      (volumeByQueue ?? []).map((p) => ({
        timestamp: p.timestamp,
        label: formatVolumeIntervalLabel(p.timestamp, dateRange.from, dateRange.to, volumeInterval),
        value: p.value,
        series: p.series ?? "Unknown",
      })),
    [volumeByQueue, dateRange.from, dateRange.to, volumeInterval]
  );

  const volumeCategoryCount = useMemo(() => {
    const { rows } = toBarChartRows(volumeBar);
    return rows.length;
  }, [volumeBar]);

  if (isError) {
    return (
      <ErrorCard
        message={error instanceof Error ? error.message : "Could not load queue metrics."}
        onRetry={() => void refetch()}
      />
    );
  }

  if (!isLoading && (queues ?? []).length === 0) {
    return (
      <div className="space-y-4">
        <SlicerBar
          slicers={slicerConfigs}
          values={values}
          onChange={setSlicerValue}
          onClear={clearAll}
          className="-mx-5 mb-0 md:-mx-8"
        />
        <EmptyState
          title={hasActiveSlicers ? "No data for selected filters" : "No queue data"}
          description={
            hasActiveSlicers
              ? "Try adjusting your slicers or clear filters to see results."
              : "No calls were offered to queues in this period."
          }
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <SlicerBar
        slicers={slicerConfigs}
        values={values}
        onChange={setSlicerValue}
        onClear={clearAll}
        className="-mx-5 mb-0 md:-mx-8"
      />
      <ServiceLevelMethodSelect className="max-w-sm" />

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
      {slaTrendError ? (
        <ErrorCard message="Could not load SLA trend." onRetry={() => window.location.reload()} />
      ) : (
        <LineChart
          title="SLA Trend"
          subtitle={subtitle}
          data={slaTrendData}
          loading={slaTrendLoading}
          showLegend
          fadeEdges={false}
          animate={false}
        />
      )}
      {showVolumeNote ? (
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
          showLegend
          height={volumeChartHeight(volumeCategoryCount)}
          maxLabels={volumeChartMaxLabels(volumeCategoryCount)}
        />
      )}
      {abandonHeatmapError ? (
        <ErrorCard message="Could not load abandon rate heatmap." onRetry={() => void refetchAbandonHeatmap()} />
      ) : (
        <HeatmapChart
          title="Abandon Rate Heatmap"
          subtitle={`${subtitle} · Green 0–3%, yellow-green 3–5%, yellow 5–8%, orange 8–10%, red above 10%`}
          data={abandonHeatmap ?? []}
          loading={abandonHeatmapLoading}
          colorScale={ABANDON_RATE_HEATMAP_COLORS}
          valueLevel={getAbandonRateHeatmapLevel}
          valueSuffix="% abandon rate"
        />
      )}
      {inboundHeatmapError ? (
        <ErrorCard
          message="Could not load inbound interaction volume heatmap."
          onRetry={() => void refetchInboundHeatmap()}
        />
      ) : (
        <HeatmapChart
          title="Inbound Interaction Volume Heatmap"
          subtitle={`${subtitle} · All inbound channels (voice, chat, email, SMS, and others)`}
          data={inboundVolumeHeatmap ?? []}
          loading={inboundHeatmapLoading}
          colorScale={INBOUND_VOLUME_HEATMAP_COLORS}
          valueSuffix="interactions"
        />
      )}
    </div>
  );
}
