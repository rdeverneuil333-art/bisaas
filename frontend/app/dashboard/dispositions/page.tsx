"use client";

import { useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { PhoneIncoming, Radio, Tag, User } from "lucide-react";
import { DonutChart } from "@/components/charts/DonutChart";
import { KPICard } from "@/components/widgets/KPICard";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { GlassCard } from "@/components/ui/GlassCard";
import { Skeleton } from "@/components/ui/Skeleton";
import { SlicerBar } from "@/components/slicers/SlicerBar";
import { useUiStore } from "@/stores/uiStore";
import { useTenantStore } from "@/stores/tenantStore";
import { buildFilterParams } from "@/hooks/useMetrics";
import { usePageSlicers } from "@/hooks/usePageSlicers";
import {
  CHANNEL_OPTIONS,
  DISPOSITION_CATEGORY_OPTIONS,
  mergeSlicerWithGlobalFilters,
} from "@/lib/slicerFilters";
import { apiClient } from "@/services/apiClient";
import { percentChange, previousPeriodRange, trendDirection } from "@/lib/periodCompare";

type DispositionItem = {
  disposition_name: string;
  count: number;
  pct: number;
  category?: string | null;
};

const DONUT_COLORS = ["#1A3A6B", "#2563eb", "#3b82f6", "#60a5fa", "#93c5fd", "#d97706", "#16a34a", "#cbd5e1"];

const SLICER_KEYS = ["queue_ids", "agent_ids", "channels", "categories"] as const;

export default function DispositionsPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const globalFilters = useUiStore((s) => s.selectedFilters);
  const queues = useTenantStore((s) => s.queues);
  const agents = useTenantStore((s) => s.agents);

  const { values, setSlicerValue, clearAll, toApiParams, hasActiveSlicers } = usePageSlicers(
    [...SLICER_KEYS],
    { apiKeys: ["queue_ids", "agent_ids", "channels"] }
  );

  const effectiveFilters = useMemo(
    () => mergeSlicerWithGlobalFilters(globalFilters, toApiParams()),
    [globalFilters, values, toApiParams]
  );

  const params = useMemo(() => buildFilterParams(dateRange, effectiveFilters), [dateRange, effectiveFilters]);
  const prevRange = previousPeriodRange(dateRange.from, dateRange.to);
  const subtitle = `${new Date(dateRange.from).toLocaleDateString()} – ${new Date(dateRange.to).toLocaleDateString()}`;

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["metrics-dispositions", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data: res } = await apiClient.get<{ items: DispositionItem[] }>("/metrics/dispositions", {
        params,
      });
      return res.items ?? [];
    },
    refetchInterval: 30_000,
  });

  const { data: prevData = [] } = useQuery({
    queryKey: ["metrics-dispositions-prev", prevRange, effectiveFilters],
    queryFn: async () => {
      const { data: res } = await apiClient.get<{ items: DispositionItem[] }>("/metrics/dispositions", {
        params: { ...params, date_from: prevRange.from, date_to: prevRange.to },
      });
      return res.items ?? [];
    },
  });

  const { data: summary } = useQuery({
    queryKey: ["metrics-summary-dispositions", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data: res } = await apiClient.get("/metrics/summary", { params });
      return res.kpis as Record<string, number>;
    },
  });

  useEffect(() => setPageTitle("Disposition Analytics"), [setPageTitle]);

  const categoryFilter = values.categories ?? [];

  const filteredData = useMemo(() => {
    if (!categoryFilter.length) return data ?? [];
    return (data ?? []).filter((row) => row.category && categoryFilter.includes(row.category));
  }, [data, categoryFilter]);

  const tableRows = useMemo(() => {
    const prevMap = new Map(prevData.map((d) => [d.disposition_name, d.count]));
    return filteredData.map((row) => {
      const prevCount = prevMap.get(row.disposition_name) ?? 0;
      const delta = percentChange(row.count, prevCount);
      return {
        disposition_name: row.disposition_name,
        category: row.category ?? "—",
        count: row.count,
        pct: row.pct,
        trend: delta !== undefined ? Math.abs(delta) : undefined,
        trendDirection: trendDirection(delta),
      };
    });
  }, [filteredData, prevData]);

  const donutData = useMemo(() => {
    const sorted = [...filteredData].sort((a, b) => b.count - a.count);
    const top = sorted.slice(0, 8);
    const rest = sorted.slice(8);
    const otherCount = rest.reduce((s, d) => s + d.count, 0);
    const slices = top.map((d, i) => ({
      label: d.disposition_name,
      value: d.count,
      color: DONUT_COLORS[i % DONUT_COLORS.length],
    }));
    if (otherCount > 0) {
      slices.push({ label: "Other", value: otherCount, color: "#cbd5e1" });
    }
    return slices;
  }, [filteredData]);

  const captureRate = useMemo(() => {
    const total = Number(summary?.total_interactions ?? 0);
    const withDisp = filteredData.reduce((s, d) => s + d.count, 0);
    if (total <= 0) return 0;
    return (withDisp / total) * 100;
  }, [filteredData, summary]);

  const slicerConfigs = useMemo(
    () => [
      {
        key: "queue_ids",
        label: "Queue",
        type: "multi-select" as const,
        icon: <PhoneIncoming className="h-3.5 w-3.5" />,
        options: queues.map((q) => ({ value: q.queue_id, label: q.name ?? q.queue_id })),
      },
      {
        key: "agent_ids",
        label: "Agent",
        type: "multi-select" as const,
        icon: <User className="h-3.5 w-3.5" />,
        options: agents.map((a) => ({ value: a.agent_id, label: a.name ?? a.agent_id })),
      },
      {
        key: "channels",
        label: "Channel",
        type: "multi-select" as const,
        icon: <Radio className="h-3.5 w-3.5" />,
        options: [...CHANNEL_OPTIONS],
      },
      {
        key: "categories",
        label: "Category",
        type: "multi-select" as const,
        icon: <Tag className="h-3.5 w-3.5" />,
        options: [...DISPOSITION_CATEGORY_OPTIONS],
      },
    ],
    [queues, agents]
  );

  if (isError) {
    return <ErrorCard message="Could not load disposition metrics." onRetry={() => void refetch()} />;
  }

  const noData = hasActiveSlicers && !isLoading && filteredData.length === 0;

  return (
    <div className="space-y-6">
      <SlicerBar
        slicers={slicerConfigs}
        values={values}
        onChange={setSlicerValue}
        onClear={clearAll}
        className="-mx-5 mb-0 md:-mx-8"
      />

      {noData ? (
        <EmptyState
          title="No data for selected filters"
          description="Try adjusting your slicers or clear filters to see results."
        />
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        {isLoading ? (
          <GlassCard glassSize="sm" className="p-4">
            <Skeleton className="h-[240px] w-full" />
          </GlassCard>
        ) : (
          <>
            <DonutChart title="Disposition Breakdown" data={donutData} height={240} showPercentLabels />
            <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
          </>
        )}
        <KPICard title="Disposition Capture Rate" value={captureRate} unit="percent" loading={isLoading} />
      </div>

      {isLoading ? (
        <div className="space-y-2 rounded-lg border p-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-10 w-full" />
          ))}
        </div>
      ) : (
        <DataTable
          columns={[
            { key: "disposition_name", label: "Disposition Name", sortable: true },
            { key: "category", label: "Category", sortable: true },
            { key: "count", label: "Count", sortable: true },
            { key: "pct", label: "% of Total", sortable: true, render: (r) => `${r.pct}%` },
            {
              key: "trend",
              label: "Trend",
              sortable: true,
              render: (r) =>
                r.trend !== undefined ? (
                  <span className={r.trendDirection === "up" ? "text-good" : "text-critical"}>
                    {r.trendDirection === "up" ? "▲" : "▼"} {Number(r.trend).toFixed(1)}%
                  </span>
                ) : (
                  "—"
                ),
            },
          ]}
          data={tableRows}
          exportable
          searchable
        />
      )}
    </div>
  );
}
