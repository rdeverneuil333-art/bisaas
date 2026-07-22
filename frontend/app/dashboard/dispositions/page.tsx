"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { DonutChart } from "@/components/charts/DonutChart";
import { KPICard } from "@/components/widgets/KPICard";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { GlassCard } from "@/components/ui/GlassCard";
import { Skeleton } from "@/components/ui/Skeleton";
import { useUiStore } from "@/stores/uiStore";
import { buildFilterParams } from "@/hooks/useMetrics";
import { apiClient } from "@/services/apiClient";
import { percentChange, previousPeriodRange, trendDirection } from "@/lib/periodCompare";

type DispositionItem = {
  disposition_name: string;
  count: number;
  pct: number;
  category?: string | null;
};

const DONUT_COLORS = ["#1A3A6B", "#2563eb", "#3b82f6", "#60a5fa", "#93c5fd", "#d97706", "#16a34a", "#cbd5e1"];

export default function DispositionsPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);
  const subtitle = `${new Date(dateRange.from).toLocaleDateString()} – ${new Date(dateRange.to).toLocaleDateString()}`;

  const params = buildFilterParams(dateRange, filters);
  const prevRange = previousPeriodRange(dateRange.from, dateRange.to);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["metrics-dispositions", dateRange, filters],
    queryFn: async () => {
      const { data: res } = await apiClient.get<{ items: DispositionItem[] }>("/metrics/dispositions", {
        params,
      });
      return res.items ?? [];
    },
  });

  const { data: prevData = [] } = useQuery({
    queryKey: ["metrics-dispositions-prev", prevRange, filters],
    queryFn: async () => {
      const { data: res } = await apiClient.get<{ items: DispositionItem[] }>("/metrics/dispositions", {
        params: { ...params, date_from: prevRange.from, date_to: prevRange.to },
      });
      return res.items ?? [];
    },
  });

  const { data: summary } = useQuery({
    queryKey: ["metrics-summary-dispositions", dateRange, filters],
    queryFn: async () => {
      const { data: res } = await apiClient.get("/metrics/summary", { params });
      return res.kpis as Record<string, number>;
    },
  });

  useEffect(() => setPageTitle("Disposition Analytics"), [setPageTitle]);

  const tableRows = useMemo(() => {
    const prevMap = new Map(prevData.map((d) => [d.disposition_name, d.count]));
    return (data ?? []).map((row) => {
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
  }, [data, prevData]);

  const donutData = useMemo(() => {
    const sorted = [...(data ?? [])].sort((a, b) => b.count - a.count);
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
  }, [data]);

  const captureRate = useMemo(() => {
    const total = Number(summary?.total_interactions ?? 0);
    const withDisp = (data ?? []).reduce((s, d) => s + d.count, 0);
    if (total <= 0) return 0;
    return (withDisp / total) * 100;
  }, [data, summary]);

  if (isError) {
    return <ErrorCard message="Could not load disposition metrics." onRetry={() => void refetch()} />;
  }

  return (
    <div className="space-y-6">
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
        <KPICard
          title="Disposition Capture Rate"
          value={captureRate}
          unit="percent"
          loading={isLoading}
        />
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
