"use client";

import { useEffect, useMemo, useState } from "react";
import { Plug, PhoneIncoming, Radio } from "lucide-react";
import { KPICard } from "@/components/widgets/KPICard";
import { LineChart } from "@/components/charts/LineChart";
import { BarChart } from "@/components/charts/BarChart";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { Card } from "@/components/ui/Card";
import { AgentDetailDrawer } from "@/components/agents/AgentDetailDrawer";
import { SlicerBar } from "@/components/slicers/SlicerBar";
import { useUiStore } from "@/stores/uiStore";
import { useTenantStore } from "@/stores/tenantStore";
import { usePageSlicers } from "@/hooks/usePageSlicers";
import { useExecutiveOverviewData } from "@/hooks/useExecutiveOverviewData";
import { CHANNEL_OPTIONS, mergeSlicerWithGlobalFilters } from "@/lib/slicerFilters";
import { KPI_THRESHOLDS, percentChange, trendDirection } from "@/lib/periodCompare";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { DateRangePicker } from "@/components/layout/DateRangePicker";
import { formatDuration } from "@/lib/utils";
import { CalendarRange } from "lucide-react";
import { ServiceLevelMethodSelect } from "@/components/metrics/ServiceLevelMethodSelect";
import { useServiceLevelMethod } from "@/hooks/useServiceLevelMethod";

type AgentRow = Record<string, unknown>;

function kpiVal(k: unknown): number {
  if (typeof k === "number") return k;
  if (k && typeof k === "object" && "value" in k) return Number((k as { value: number }).value) || 0;
  return Number(k) || 0;
}

function kpiTrend(
  key: string,
  current: Record<string, unknown> | undefined,
  previous: Record<string, unknown> | undefined
) {
  const cur = kpiVal(current?.[key]);
  const prev = kpiVal(previous?.[key]);
  const delta = percentChange(cur, prev);
  return {
    trend: delta !== undefined ? Math.abs(delta) : undefined,
    trendDirection: trendDirection(delta),
  };
}

const SLICER_KEYS = ["connector_ids", "queue_ids", "channels"] as const;

export default function ExecutiveOverviewPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const globalFilters = useUiStore((s) => s.selectedFilters);
  const connectors = useTenantStore((s) => s.connectors);
  const queues = useTenantStore((s) => s.queues);
  const [selectedAgent, setSelectedAgent] = useState<AgentRow | null>(null);
  const { option: slOption } = useServiceLevelMethod();

  const { values, setSlicerValue, clearAll, toApiParams, hasActiveSlicers } = usePageSlicers([
    ...SLICER_KEYS,
  ]);

  const effectiveFilters = useMemo(
    () => mergeSlicerWithGlobalFilters(globalFilters, toApiParams()),
    [globalFilters, values, toApiParams]
  );

  const {
    current,
    previous,
    compareLoading,
    volume,
    buckets,
    agents,
    sparklines,
  } = useExecutiveOverviewData(effectiveFilters);

  const kpis = current.data;
  const prevKpis = previous.data;
  const kpiLoading = current.isLoading || compareLoading;
  const kpiError = current.isError;
  const refetchKpis = current.refetch;

  useEffect(() => {
    setPageTitle("Executive Overview");
  }, [setPageTitle]);

  const subtitle = `${new Date(dateRange.from).toLocaleDateString()} – ${new Date(dateRange.to).toLocaleDateString()}`;

  const slicerConfigs = useMemo(
    () => [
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
      {
        key: "queue_ids",
        label: "Queue",
        type: "multi-select" as const,
        icon: <PhoneIncoming className="h-3.5 w-3.5" />,
        options: queues.map((q) => ({
          value: q.queue_id,
          label: q.name ?? q.queue_id,
        })),
      },
      {
        key: "channels",
        label: "Channel",
        type: "multi-select" as const,
        icon: <Radio className="h-3.5 w-3.5" />,
        options: [...CHANNEL_OPTIONS],
      },
    ],
    [connectors, queues]
  );

  if (kpiError) {
    return <ErrorCard message="Could not load dashboard metrics." onRetry={() => void refetchKpis()} />;
  }

  const agentRows = (agents.data ?? []).map((row: Record<string, unknown>) => ({
    agent_id: row.agent_id,
    name: row.agent_name ?? row.name,
    team: row.team_name ?? row.team,
    calls_handled: row.total_interactions ?? row.calls_handled,
    aht: row.avg_handle_time ?? row.aht,
    csat: row.csat_avg ?? row.csat,
    fcr_rate: row.fcr_rate,
    abandon_rate: row.abandon_rate,
  }));

  const kpiDefs = [
    { key: "total_interactions", title: "Total Interactions", unit: "count" as const },
    { key: "abandon_rate", title: "Abandon Rate", unit: "percent" as const },
    { key: "avg_handle_time", title: "Avg Handle Time", unit: "seconds" as const },
    { key: "service_level", title: `Service Level (${slOption.label})`, unit: "percent" as const },
    { key: "csat_avg", title: "CSAT Score", unit: "score" as const },
    { key: "fcr_rate", title: "FCR Rate", unit: "percent" as const },
  ];

  const noData =
    hasActiveSlicers &&
    !kpiLoading &&
    kpiVal(kpis?.total_interactions) === 0 &&
    (agents.data ?? []).length === 0;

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

      {noData ? (
        <EmptyState
          title="No data for selected filters"
          description="Try adjusting your slicers or clear filters to see results."
        />
      ) : null}

      <Card
        aria-label="Reporting period"
        className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between md:p-5"
      >
        <div className="flex min-w-0 items-start gap-3">
          <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-700 dark:bg-brand-800/60 dark:text-accent">
            <CalendarRange className="h-[18px] w-[18px]" aria-hidden />
          </div>
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Reporting period</h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Snapshot for <span className="font-medium text-slate-700 dark:text-slate-300">{subtitle}</span>.
              KPI trends compare against the prior equivalent period.
            </p>
          </div>
        </div>
        <div className="shrink-0">
          <DateRangePicker />
        </div>
      </Card>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6">
        {kpiDefs.map(({ key, title, unit }) => {
          const { trend, trendDirection: dir } = kpiTrend(key, kpis, prevKpis);
          return (
            <KPICard
              key={key}
              title={title}
              value={kpiVal(kpis?.[key])}
              unit={unit}
              loading={kpiLoading || sparklines.isLoading}
              trend={trend}
              trendDirection={dir}
              trendLabel="vs previous period"
              sparklineData={sparklines[key as keyof typeof sparklines] as { value: number }[]}
              threshold={KPI_THRESHOLDS[key]}
            />
          );
        })}
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <div className="lg:col-span-3">
          {volume.isError ? (
            <ErrorCard message="Could not load volume trend." onRetry={() => void volume.refetch()} />
          ) : (
            <LineChart title="Volume Trend" subtitle={subtitle} data={volume.data ?? []} loading={volume.isLoading} showLegend />
          )}
        </div>
        <div className="lg:col-span-2">
          {buckets.isError ? (
            <ErrorCard message="Could not load handle time distribution." onRetry={() => void buckets.refetch()} />
          ) : (
            <BarChart
              title="Handle Time Distribution"
              subtitle={subtitle}
              data={buckets.data ?? []}
              loading={buckets.isLoading}
              showPercentLabels
            />
          )}
        </div>
      </div>

      <section aria-label="Top agents by CSAT">
        <SectionHeader title="Top Agents" description="Ranked by CSAT score for the selected period" />
        {agents.isError ? (
          <ErrorCard message="Could not load agent rankings." onRetry={() => void agents.refetch()} />
        ) : (
          <DataTable
            columns={[
              { key: "name", label: "Name", sortable: true },
              { key: "team", label: "Team", sortable: true },
              { key: "calls_handled", label: "Calls Handled", sortable: true },
              {
                key: "aht",
                label: "AHT",
                sortable: true,
                render: (r) => formatDuration(Number(r.aht)),
              },
              { key: "csat", label: "CSAT", sortable: true },
              { key: "fcr_rate", label: "FCR Rate", sortable: true },
              { key: "abandon_rate", label: "Abandon Rate", sortable: true },
            ]}
            data={agentRows as Record<string, unknown>[]}
            loading={agents.isLoading}
            pagination={false}
            onRowClick={(row) => setSelectedAgent(row as AgentRow)}
          />
        )}
      </section>

      {selectedAgent && (
        <AgentDetailDrawer agent={selectedAgent} onClose={() => setSelectedAgent(null)} />
      )}
    </div>
  );
}
