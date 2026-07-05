"use client";

import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { LineChart } from "@/components/charts/LineChart";
import { BarChart } from "@/components/charts/BarChart";
import { DataTable } from "@/components/tables/DataTable";
import { KPICard } from "@/components/widgets/KPICard";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { Skeleton } from "@/components/ui/Skeleton";
import { useUiStore } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";
import { buildFilterParams } from "@/hooks/useMetrics";
import { formatDuration, formatInTenantTimezone } from "@/lib/utils";
import { useTenantStore } from "@/stores/tenantStore";

type AgentRow = Record<string, unknown>;
type TrendPoint = { timestamp: string; value: number; series?: string };

const DRAWER_TABS = ["Overview", "Trends", "Interactions", "Dispositions"] as const;
type DrawerTab = (typeof DRAWER_TABS)[number];

function thirtyDaysAgoIso(): string {
  const d = new Date();
  d.setDate(d.getDate() - 30);
  return d.toISOString();
}

function AgentDrawer({
  agent,
  onClose,
  dateRange,
  filters,
}: {
  agent: AgentRow;
  onClose: () => void;
  dateRange: { from: string; to: string };
  filters: ReturnType<typeof useUiStore.getState>["selectedFilters"];
}) {
  const timezone = useTenantStore((s) => s.tenant?.timezone ?? "UTC");
  const [activeTab, setActiveTab] = useState<DrawerTab>("Overview");
  const agentId = String(agent.agent_id ?? agent.name ?? "");
  const displayName = String(agent.name ?? agent.agent_name ?? "Agent");
  const drawerSubtitle = useMemo(() => {
    const from = new Date(thirtyDaysAgoIso()).toLocaleDateString();
    const to = new Date().toLocaleDateString();
    return `${from} – ${to}`;
  }, []);

  const {
    data: ahtTrend,
    isLoading: ahtLoading,
    isError: ahtError,
    refetch: refetchAht,
  } = useQuery({
    queryKey: ["agent-aht-trend", agentId],
    enabled: Boolean(agentId) && activeTab === "Trends",
    queryFn: async () => {
      const { data } = await apiClient.get<TrendPoint[]>("/metrics/trend", {
        params: {
          metric: "aht",
          interval: "day",
          date_from: thirtyDaysAgoIso(),
          date_to: new Date().toISOString(),
          agent_ids: [agentId],
        },
      });
      return data;
    },
  });

  const {
    data: csatTrend,
    isLoading: csatLoading,
    isError: csatError,
    refetch: refetchCsat,
  } = useQuery({
    queryKey: ["agent-csat-trend", agentId],
    enabled: Boolean(agentId) && activeTab === "Trends",
    queryFn: async () => {
      const { data } = await apiClient.get<TrendPoint[]>("/metrics/trend", {
        params: {
          metric: "csat",
          interval: "day",
          date_from: thirtyDaysAgoIso(),
          date_to: new Date().toISOString(),
          agent_ids: [agentId],
        },
      });
      return data;
    },
  });

  const {
    data: recentInteractions,
    isLoading: interactionsLoading,
    isError: interactionsError,
    refetch: refetchInteractions,
  } = useQuery({
    queryKey: ["agent-interactions", agentId],
    enabled: Boolean(agentId) && activeTab === "Interactions",
    queryFn: async () => {
      const { data } = await apiClient.get("/interactions", {
        params: { agent_id: agentId, limit: 20 },
      });
      return data.items ?? [];
    },
  });

  const {
    data: dispositionItems = [],
    isLoading: dispositionsLoading,
    isError: dispositionsError,
    refetch: refetchDispositions,
  } = useQuery({
    queryKey: ["agent-dispositions", agentId, dateRange, filters],
    enabled: Boolean(agentId) && activeTab === "Dispositions",
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: { disposition_name: string; count: number }[] }>(
        "/metrics/dispositions",
        {
          params: {
            ...buildFilterParams(dateRange, filters),
            agent_ids: [agentId],
          },
        }
      );
      return data.items ?? [];
    },
  });

  return (
    <div
      className="fixed inset-y-0 right-0 z-20 w-full max-w-md overflow-y-auto border-l bg-white p-6 shadow-xl dark:bg-slate-900"
      role="dialog"
      aria-label={`Agent detail for ${displayName}`}
    >
      <button
        type="button"
        className="mb-4 rounded text-sm text-slate-500 focus-visible:ring-2 focus-visible:ring-brand-500"
        onClick={onClose}
        aria-label="Close agent detail drawer"
      >
        Close
      </button>
      <div className="flex items-center gap-3">
        <div
          className="flex h-12 w-12 items-center justify-center rounded-full bg-brand-600 text-white"
          aria-hidden
        >
          {displayName.slice(0, 2).toUpperCase()}
        </div>
        <div>
          <h3 className="font-semibold">{displayName}</h3>
          <p className="text-sm text-slate-500">{String(agent.team ?? agent.team_name ?? "—")}</p>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap gap-1 border-b pb-2" role="tablist" aria-label="Agent detail sections">
        {DRAWER_TABS.map((tab) => (
          <button
            key={tab}
            type="button"
            role="tab"
            aria-selected={activeTab === tab}
            className={`rounded px-2 py-1 text-xs focus-visible:ring-2 focus-visible:ring-brand-500 ${
              activeTab === tab ? "bg-brand-50 text-brand-700 dark:bg-brand-900/30" : "text-slate-600"
            }`}
            onClick={() => setActiveTab(tab)}
          >
            {tab}
          </button>
        ))}
      </div>

      {activeTab === "Overview" && (
        <div className="mt-4 grid grid-cols-2 gap-2">
          <KPICard title="Calls Handled" value={Number(agent.calls_handled ?? agent.total_interactions ?? 0)} />
          <KPICard title="CSAT" value={Number(agent.csat ?? agent.csat_avg ?? 0)} unit="score" />
        </div>
      )}

      {activeTab === "Trends" && (
        <div className="mt-4 space-y-4">
          {ahtError ? (
            <ErrorCard message="Could not load AHT trend." onRetry={() => void refetchAht()} />
          ) : (
            <LineChart title="AHT Trend (30 days)" subtitle={drawerSubtitle} data={ahtTrend ?? []} loading={ahtLoading} />
          )}
          {csatError ? (
            <ErrorCard message="Could not load CSAT trend." onRetry={() => void refetchCsat()} />
          ) : (
            <LineChart title="CSAT Trend (30 days)" subtitle={drawerSubtitle} data={csatTrend ?? []} loading={csatLoading} />
          )}
        </div>
      )}

      {activeTab === "Interactions" && (
        <section className="mt-4">
          <h4 className="mb-2 text-sm font-semibold">Recent Interactions</h4>
          {interactionsError ? (
            <ErrorCard message="Could not load recent interactions." onRetry={() => void refetchInteractions()} />
          ) : interactionsLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-10 w-full" />
              ))}
            </div>
          ) : (
            <ul className="space-y-2 text-sm">
              {(recentInteractions as Record<string, unknown>[]).length === 0 ? (
                <li className="text-slate-500">No interactions in this period</li>
              ) : (
                (recentInteractions as Record<string, unknown>[]).map((ix) => (
                  <li key={String(ix.interaction_id)} className="rounded border px-3 py-2 dark:border-slate-700">
                    <p className="font-medium">{String(ix.queue_name ?? "—")}</p>
                    <p className="text-xs text-slate-500">
                      {ix.started_at
                        ? formatInTenantTimezone(String(ix.started_at), timezone, "dd MMM HH:mm")
                        : "—"}
                      {" · "}
                      {formatDuration(Number(ix.duration_seconds ?? 0))}
                      {ix.abandoned ? " · Abandoned" : ""}
                    </p>
                  </li>
                ))
              )}
            </ul>
          )}
        </section>
      )}

      {activeTab === "Dispositions" && (
        <section className="mt-4">
          {dispositionsError ? (
            <ErrorCard message="Could not load agent dispositions." onRetry={() => void refetchDispositions()} />
          ) : dispositionsLoading ? (
            <Skeleton className="h-[280px] w-full" />
          ) : dispositionItems.length === 0 ? (
            <EmptyState
              title="No dispositions"
              description="No disposition codes recorded for this agent in the selected period."
            />
          ) : (
            <BarChart
              title={`Dispositions for ${displayName}`}
              data={dispositionItems.map((d) => ({ label: d.disposition_name, value: d.count }))}
              horizontal
              height={280}
            />
          )}
        </section>
      )}
    </div>
  );
}

export default function AgentsPage() {
  const searchParams = useSearchParams();
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const [selected, setSelected] = useState<AgentRow | null>(null);
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);

  const {
    data: agents,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["agents-list", dateRange, filters],
    queryFn: async () => {
      const { data: res } = await apiClient.get("/metrics/agents", {
        params: buildFilterParams(dateRange, filters),
      });
      if (!Array.isArray(res)) throw new Error("Invalid agents response");
      return res;
    },
  });

  useEffect(() => setPageTitle("Agent Performance"), [setPageTitle]);

  useEffect(() => {
    const agentParam = searchParams.get("agent");
    if (!agentParam || !agents?.length) return;
    const match = (agents as AgentRow[]).find(
      (a) => String(a.agent_id) === agentParam || String(a.agent_name) === agentParam
    );
    if (match) setSelected(match);
  }, [searchParams, agents]);

  const tableData = (agents ?? []).map((row: AgentRow) => ({
    ...row,
    name: row.agent_name ?? row.name,
    team: row.team_name ?? row.team,
    calls_handled: row.total_interactions ?? row.calls_handled,
    aht: row.avg_handle_time ?? row.aht,
    csat: row.csat_avg ?? row.csat,
  }));

  if (isError) {
    return (
      <ErrorCard
        message={error instanceof Error ? error.message : "Could not load agent performance."}
        onRetry={() => void refetch()}
      />
    );
  }

  return (
    <div className="space-y-4">
      <DataTable
        columns={[
          { key: "name", label: "Agent Name", sortable: true },
          { key: "team", label: "Team", sortable: true },
          { key: "calls_handled", label: "Calls Handled", sortable: true },
          {
            key: "aht",
            label: "AHT",
            sortable: true,
            render: (r) => formatDuration(Number(r.aht)),
          },
          { key: "avg_queue_time", label: "Avg Queue Time", sortable: true },
          { key: "fcr_rate", label: "FCR Rate", sortable: true },
          { key: "csat", label: "CSAT Avg", sortable: true },
          { key: "transfer_rate", label: "Transfer Rate", sortable: true },
          { key: "contacts_per_hour", label: "Contacts/Hour", sortable: true },
        ]}
        data={tableData}
        loading={isLoading}
        onRowClick={setSelected}
        exportable
      />

      {selected && (
        <AgentDrawer
          agent={selected}
          onClose={() => setSelected(null)}
          dateRange={dateRange}
          filters={filters}
        />
      )}
    </div>
  );
}
