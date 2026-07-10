"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { LineChart } from "@/components/charts/LineChart";
import { KPICard } from "@/components/widgets/KPICard";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { Skeleton } from "@/components/ui/Skeleton";
import { apiClient } from "@/services/apiClient";
import { formatDuration } from "@/lib/utils";

export type AgentRow = Record<string, unknown>;

type TrendPoint = { timestamp: string; value: number; series?: string };

function thirtyDaysAgoIso(): string {
  const d = new Date();
  d.setDate(d.getDate() - 30);
  return d.toISOString();
}

type Props = {
  agent: AgentRow;
  onClose: () => void;
};

export function AgentDetailDrawer({ agent, onClose }: Props) {
  const agentId = String(agent.agent_id ?? agent.name ?? "");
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
    enabled: Boolean(agentId),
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
    enabled: Boolean(agentId),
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
    enabled: Boolean(agentId),
    queryFn: async () => {
      const { data } = await apiClient.get("/interactions", {
        params: { agent_id: agentId, limit: 20 },
      });
      return data.items ?? [];
    },
  });

  const displayName = String(agent.name ?? agent.agent_name ?? "Agent");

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
      <div className="mt-4 grid grid-cols-2 gap-2">
        <KPICard
          title="Calls Handled"
          value={Number(agent.calls_handled ?? agent.total_interactions ?? 0)}
        />
        <KPICard title="CSAT" value={Number(agent.csat ?? agent.csat_avg ?? 0)} unit="score" />
      </div>
      <div className="mt-4 space-y-4">
        {ahtError ? (
          <ErrorCard message="Could not load AHT trend." onRetry={() => void refetchAht()} />
        ) : (
          <LineChart
            title="AHT Trend (30 days)"
            subtitle={drawerSubtitle}
            data={ahtTrend ?? []}
            loading={ahtLoading}
          />
        )}
        {csatError ? (
          <ErrorCard message="Could not load CSAT trend." onRetry={() => void refetchCsat()} />
        ) : (
          <LineChart
            title="CSAT Trend (30 days)"
            subtitle={drawerSubtitle}
            data={csatTrend ?? []}
            loading={csatLoading}
          />
        )}
        <section>
          <h4 className="mb-2 text-sm font-semibold">Recent Interactions</h4>
          {interactionsError ? (
            <ErrorCard
              message="Could not load recent interactions."
              onRetry={() => void refetchInteractions()}
            />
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
                  <li
                    key={String(ix.interaction_id)}
                    className="rounded border px-3 py-2 dark:border-slate-700"
                  >
                    <p className="font-medium">{String(ix.queue_name ?? "—")}</p>
                    <p className="text-xs text-slate-500">
                      {ix.started_at ? new Date(String(ix.started_at)).toLocaleString() : "—"}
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
      </div>
    </div>
  );
}
