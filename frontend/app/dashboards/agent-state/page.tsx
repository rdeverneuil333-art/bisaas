"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Info } from "lucide-react";
import { DashboardShell, KpiTile } from "@/components/dashboards/DashboardShell";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { apiClient } from "@/services/apiClient";
import { agentInitials, formatMetricValue, todayRangeIso } from "@/lib/dashboardUtils";
import { cn } from "@/lib/utils";

type AgentState = "available" | "on_call" | "acw" | "unavailable" | "unknown";

type AgentCard = {
  agent_id: string;
  name: string;
  team_name: string;
  state: AgentState;
  queue_name: string;
  calls_today: number;
  state_minutes: number;
};

const STATE_STYLES: Record<
  AgentState,
  { label: string; badge: string; border: string; avatar: string }
> = {
  available: {
    label: "Available",
    badge: "bg-green-500/20 text-green-400",
    border: "border-green-500/40",
    avatar: "bg-green-500/30 text-green-300",
  },
  on_call: {
    label: "On Call",
    badge: "bg-sky-500/20 text-sky-400",
    border: "border-sky-500/40",
    avatar: "bg-sky-500/30 text-sky-300",
  },
  acw: {
    label: "ACW",
    badge: "bg-amber-500/20 text-amber-400",
    border: "border-amber-500/40",
    avatar: "bg-amber-500/30 text-amber-300",
  },
  unavailable: {
    label: "Unavailable",
    badge: "bg-red-500/20 text-red-400",
    border: "border-red-500/40",
    avatar: "bg-red-500/30 text-red-300",
  },
  unknown: {
    label: "Unknown",
    badge: "bg-slate-500/20 text-slate-400",
    border: "border-slate-500/40",
    avatar: "bg-slate-500/30 text-slate-300",
  },
};

export default function AgentStatePage() {
  const liveMetrics = useRealtimeStore((s) => s.liveMetrics);
  const queueStatuses = useRealtimeStore((s) => s.queueStatuses);
  const agentsPresence = useRealtimeStore((s) => s.agentsPresence);
  const [filter, setFilter] = useState<AgentState | "all">("all");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<"name" | "state" | "calls" | "time">("name");

  const waiting = useMemo(
    () => queueStatuses.reduce((sum, q) => sum + q.waiting, 0),
    [queueStatuses]
  );

  const { data: agentMetrics = [] } = useQuery({
    queryKey: ["dash-agents"],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/agents", {
        params: { ...todayRangeIso(), limit: 200 },
      });
      return data as {
        agent_id: string;
        agent_name: string;
        team_name?: string;
        total_interactions: number;
      }[];
    },
    refetchInterval: 60_000,
  });

  const agents: AgentCard[] = useMemo(() => {
    const metricsById = new Map(agentMetrics.map((a) => [a.agent_id, a]));
    const presenceById = new Map(agentsPresence.map((a) => [a.agent_id, a]));

    const ids = new Set([
      ...agentMetrics.map((a) => a.agent_id),
      ...agentsPresence.map((a) => a.agent_id),
    ]);

    return [...ids].map((id) => {
      const presence = presenceById.get(id);
      const metrics = metricsById.get(id);
      const rawState = presence?.status ?? "offline";
      const state: AgentState =
        rawState === "available"
          ? "available"
          : rawState === "on_call"
            ? "on_call"
            : rawState === "acw"
              ? "acw"
              : rawState === "offline"
                ? "unavailable"
                : "unknown";
      return {
        agent_id: id,
        name: presence?.name ?? metrics?.agent_name ?? id,
        team_name: presence?.team_name ?? metrics?.team_name ?? "—",
        state,
        queue_name: "—",
        calls_today: metrics?.total_interactions ?? 0,
        state_minutes: state === "acw" ? 4 : state === "unavailable" ? 16 : 0,
      };
    });
  }, [agentMetrics, agentsPresence]);

  const filtered = useMemo(() => {
    let rows = agents.filter((a) =>
      a.name.toLowerCase().includes(search.trim().toLowerCase())
    );
    if (filter !== "all") rows = rows.filter((a) => a.state === filter);
    rows.sort((a, b) => {
      if (sortBy === "calls") return b.calls_today - a.calls_today;
      if (sortBy === "state") return a.state.localeCompare(b.state);
      if (sortBy === "time") return b.state_minutes - a.state_minutes;
      return a.name.localeCompare(b.name);
    });
    return rows;
  }, [agents, filter, search, sortBy]);

  return (
    <DashboardShell title="Agent State Board" loginPath="/dashboards/agent-state">
      <div className="grid h-full min-h-0 grid-rows-[20%_80%] gap-2 p-2">
        <section className="grid grid-cols-6 gap-2">
          <KpiTile label="Available Now" value={String(Math.round(Number(liveMetrics.agents_available ?? 0)))} metricKey="agents_available" valueClassName="text-green-400" />
          <KpiTile label="On Call" value={String(Math.round(Number(liveMetrics.agents_occupied_approx ?? 0)))} metricKey="agents_occupied_approx" valueClassName="text-sky-400" />
          <KpiTile label="In After Call Work" value={String(Math.round(Number(liveMetrics.agents_in_acw_approx ?? 0)))} metricKey="agents_in_acw_approx" valueClassName="text-amber-400" />
          <KpiTile label="Calls Active Now" value={String(Math.round(Number(liveMetrics.calls_active ?? 0)))} metricKey="calls_active" />
          <KpiTile label="Calls Waiting" value={String(waiting)} metricKey="queued_now" valueClassName={waiting > 3 ? "text-amber-400" : "text-white"} />
          <KpiTile label="Total Calls Today" value={String(Math.round(Number(liveMetrics.calls_offered ?? 0)))} metricKey="calls_offered" />
        </section>

        <section className="flex min-h-0 flex-col overflow-hidden rounded-lg border border-white/10 bg-white/5 p-2">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <div className="flex gap-1">
              {(["all", "available", "on_call", "acw", "unavailable"] as const).map((f) => (
                <button
                  key={f}
                  type="button"
                  onClick={() => setFilter(f)}
                  className={cn(
                    "rounded px-2 py-1 text-xs capitalize",
                    filter === f ? "bg-sky-500/30 text-sky-300" : "bg-white/5 text-slate-400"
                  )}
                >
                  {f === "all" ? "All" : f.replace("_", " ")}
                </button>
              ))}
            </div>
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search agents…"
              className="rounded border border-white/10 bg-gray-900 px-2 py-1 text-xs text-white"
            />
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
              className="rounded border border-white/10 bg-gray-900 px-2 py-1 text-xs text-white"
            >
              <option value="name">By Name</option>
              <option value="state">By State</option>
              <option value="calls">By Calls Today</option>
              <option value="time">By Time in State</option>
            </select>
            <span
              className="ml-auto inline-flex items-center gap-1 rounded bg-white/5 px-2 py-1 text-[10px] text-slate-400"
              title="States approximated from interaction data. Accurate with live CCaaS connector."
            >
              <Info className="h-3 w-3" />
              States approximated from interaction data
            </span>
          </div>

          <div className="min-h-0 flex-1 overflow-auto">
            <div className="grid grid-cols-3 gap-2 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6">
              {filtered.map((agent) => {
                const style = STATE_STYLES[agent.state];
                const pulseAcw = agent.state === "acw" && agent.state_minutes > 3;
                const pulseUnavail = agent.state === "unavailable" && agent.state_minutes > 15;
                return (
                  <div
                    key={agent.agent_id}
                    className={cn(
                      "rounded-lg border bg-gray-900/60 p-2",
                      style.border,
                      pulseAcw && "animate-pulse border-amber-400",
                      pulseUnavail && "animate-pulse border-red-400"
                    )}
                  >
                    <div className="flex items-center gap-2">
                      <div
                        className={cn(
                          "flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-bold",
                          style.avatar
                        )}
                      >
                        {agentInitials(agent.name)}
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-xs font-semibold text-white">{agent.name}</p>
                        <span className={cn("rounded px-1 py-0.5 text-[9px] font-semibold", style.badge)}>
                          {style.label}
                        </span>
                      </div>
                    </div>
                    <p className="mt-2 text-[10px] text-slate-500">
                      Time in state: {agent.state_minutes > 0 ? `${agent.state_minutes}m` : "—"}
                    </p>
                    <p className="truncate text-[10px] text-slate-500">{agent.queue_name}</p>
                    <p className="mt-1 text-xs text-slate-300">
                      Today: {formatMetricValue(agent.calls_today)}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </div>
    </DashboardShell>
  );
}
