"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart } from "@/components/charts/BarChart";
import { DashboardShell, KpiTile } from "@/components/dashboards/DashboardShell";
import { apiClient } from "@/services/apiClient";
import { agentInitials, formatPercentValue, performanceTextClass, todayRangeIso } from "@/lib/dashboardUtils";
import { cn, formatDuration } from "@/lib/utils";

type RankMetric = "csat_avg" | "total_interactions" | "fcr_rate" | "avg_handle_time" | "transfer_rate";

const RANK_OPTIONS: { id: RankMetric; label: string }[] = [
  { id: "csat_avg", label: "CSAT" },
  { id: "total_interactions", label: "Calls Handled" },
  { id: "fcr_rate", label: "FCR Rate" },
  { id: "avg_handle_time", label: "AHT" },
  { id: "transfer_rate", label: "Transfer Rate" },
];

function medal(rank: number) {
  if (rank === 1) return "🥇";
  if (rank === 2) return "🥈";
  if (rank === 3) return "🥉";
  return String(rank);
}

function distributionBands(
  metric: RankMetric,
  agents: {
    total_interactions: number;
    avg_handle_time: number;
    fcr_rate: number;
    csat_avg: number;
  }[]
) {
  if (metric === "csat_avg") {
    const bands = { "1-2": 0, "3": 0, "4": 0, "5": 0 };
    agents.forEach((a) => {
      const v = a.csat_avg ?? 0;
      if (v < 2.5) bands["1-2"] += 1;
      else if (v < 3.5) bands["3"] += 1;
      else if (v < 4.5) bands["4"] += 1;
      else bands["5"] += 1;
    });
    return Object.entries(bands).map(([label, value]) => ({ label, value }));
  }
  if (metric === "avg_handle_time") {
    const bands = { "<2m": 0, "2-5m": 0, "5-10m": 0, ">10m": 0 };
    agents.forEach((a) => {
      const v = a.avg_handle_time ?? 0;
      if (v < 120) bands["<2m"] += 1;
      else if (v < 300) bands["2-5m"] += 1;
      else if (v < 600) bands["5-10m"] += 1;
      else bands[">10m"] += 1;
    });
    return Object.entries(bands).map(([label, value]) => ({ label, value }));
  }
  if (metric === "fcr_rate") {
    const bands = { "<50%": 0, "50-70%": 0, "70-85%": 0, ">85%": 0 };
    agents.forEach((a) => {
      const v = a.fcr_rate ?? 0;
      if (v < 50) bands["<50%"] += 1;
      else if (v < 70) bands["50-70%"] += 1;
      else if (v < 85) bands["70-85%"] += 1;
      else bands[">85%"] += 1;
    });
    return Object.entries(bands).map(([label, value]) => ({ label, value }));
  }
  const values = agents.map((a) => a.total_interactions ?? 0).sort((x, y) => x - y);
  if (values.length === 0) return [];
  const q = (p: number) => values[Math.floor((values.length - 1) * p)] ?? 0;
  const q1 = q(0.25);
  const q2 = q(0.5);
  const q3 = q(0.75);
  const bands = { Q1: 0, Q2: 0, Q3: 0, Q4: 0 };
  agents.forEach((a) => {
    const v = a.total_interactions ?? 0;
    if (v <= q1) bands.Q1 += 1;
    else if (v <= q2) bands.Q2 += 1;
    else if (v <= q3) bands.Q3 += 1;
    else bands.Q4 += 1;
  });
  return Object.entries(bands).map(([label, value]) => ({ label, value }));
}

export default function LeaderboardPage() {
  const [rankBy, setRankBy] = useState<RankMetric>("csat_avg");

  const { data: agents = [] } = useQuery({
    queryKey: ["dash-leaderboard-agents"],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/agents", {
        params: { ...todayRangeIso(), limit: 100, sort_by: "total_interactions" },
      });
      return data as {
        agent_id: string;
        agent_name: string;
        team_name?: string;
        total_interactions: number;
        avg_handle_time: number;
        fcr_rate: number;
        csat_avg: number;
        transfer_rate: number;
      }[];
    },
    refetchInterval: 60_000,
  });

  const ranked = useMemo(() => {
    const higherBetter = rankBy !== "avg_handle_time" && rankBy !== "transfer_rate";
    return [...agents].sort((a, b) => {
      const av = Number(a[rankBy] ?? 0);
      const bv = Number(b[rankBy] ?? 0);
      return higherBetter ? bv - av : av - bv;
    });
  }, [agents, rankBy]);

  // Team CSAT, FCR and AHT come from the backend over all of today's contacts, so each call
  // counts once. Averaging the per-agent values would weigh an agent with 1 call like one with 200.
  const { data: teamKpis } = useQuery({
    queryKey: ["dash-leaderboard-team"],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/summary", { params: todayRangeIso() });
      return (data.kpis ?? {}) as { csat_avg?: number | null; fcr_rate?: number | null; avg_handle_time?: number | null };
    },
    refetchInterval: 60_000,
  });

  const teamStats = useMemo(() => {
    const totalCalls = agents.reduce((s, a) => s + a.total_interactions, 0);
    return {
      totalCalls,
      csat: Number(teamKpis?.csat_avg ?? 0),
      fcr: Number(teamKpis?.fcr_rate ?? 0),
      aht: Number(teamKpis?.avg_handle_time ?? 0),
    };
  }, [agents, teamKpis]);

  const distData = useMemo(() => distributionBands(rankBy, agents), [rankBy, agents]);

  const topPerformer = ranked[0];
  const avgSelected =
    ranked.reduce((s, a) => s + Number(a[rankBy] ?? 0), 0) / Math.max(ranked.length, 1);
  const stdDev = Math.sqrt(
    ranked.reduce((s, a) => s + (Number(a[rankBy] ?? 0) - avgSelected) ** 2, 0) /
      Math.max(ranked.length, 1)
  );

  function formatRankValue(agent: (typeof agents)[0]) {
    const v = Number(agent[rankBy] ?? 0);
    if (rankBy === "avg_handle_time") return formatDuration(v);
    if (rankBy.includes("rate") || rankBy === "fcr_rate") return formatPercentValue(v);
    if (rankBy === "csat_avg") return v.toFixed(2);
    return String(Math.round(v));
  }

  return (
    <DashboardShell title="Team Leaderboard" loginPath="/dashboards/leaderboard">
      <div className="grid h-full min-h-0 grid-rows-[15%_85%] gap-2 p-2">
        <section className="grid grid-cols-5 gap-2">
          <KpiTile label="Calls Handled Today" value={teamStats.totalCalls.toLocaleString()} />
          <KpiTile label="Team CSAT Average" value={teamStats.csat.toFixed(2)} valueClassName={performanceTextClass(teamStats.csat, 4)} />
          <KpiTile label="Team FCR Rate" value={formatPercentValue(teamStats.fcr)} valueClassName={performanceTextClass(teamStats.fcr, 75)} />
          <KpiTile label="Team AHT Average" value={formatDuration(teamStats.aht)} />
          <div className="flex flex-col justify-center rounded-lg border border-white/10 bg-white/5 px-3">
            <label className="text-[10px] uppercase text-slate-500">Rank by</label>
            <select
              value={rankBy}
              onChange={(e) => setRankBy(e.target.value as RankMetric)}
              className="mt-1 rounded border border-white/10 bg-gray-900 text-sm text-white"
            >
              {RANK_OPTIONS.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
        </section>

        <section className="grid min-h-0 grid-cols-[60%_40%] gap-2">
          <div className="min-h-0 overflow-auto rounded-lg border border-white/10 bg-white/5 p-2">
            {ranked.map((agent, idx) => {
              const rank = idx + 1;
              const isTop = rank <= 3;
              const isBottom = rank > ranked.length - 3 && ranked.length > 6;
              return (
                <div
                  key={agent.agent_id}
                  className={cn(
                    "mb-1 flex items-center gap-3 rounded border border-white/5 px-2 py-2 transition-all",
                    isTop && "bg-amber-500/5",
                    isBottom && "bg-red-500/5"
                  )}
                >
                  <span className="w-8 text-center text-sm">{medal(rank)}</span>
                  <div className="flex h-8 w-8 items-center justify-center rounded-full bg-sky-500/20 text-xs font-bold text-sky-300">
                    {agentInitials(agent.agent_name)}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-white">{agent.agent_name}</p>
                    <p className="text-[10px] text-slate-500">{agent.team_name ?? "—"}</p>
                  </div>
                  <p
                    className={cn(
                      "text-lg font-bold tabular-nums",
                      rankBy === "csat_avg"
                        ? performanceTextClass(Number(agent.csat_avg), 4)
                        : "text-white"
                    )}
                  >
                    {formatRankValue(agent)}
                  </p>
                  <div className="hidden text-[10px] text-slate-500 md:block">
                    <span>{agent.total_interactions} calls</span>
                    <span className="mx-1">·</span>
                    <span>{formatDuration(agent.avg_handle_time)}</span>
                    <span className="mx-1">·</span>
                    <span>CSAT {agent.csat_avg.toFixed(1)}</span>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="flex min-h-0 flex-col rounded-lg border border-white/10 bg-white/5 p-2">
            <h3 className="mb-1 text-xs font-semibold text-white">
              Team Distribution — {RANK_OPTIONS.find((o) => o.id === rankBy)?.label}
            </h3>
            <BarChart
              title=""
              data={distData}
              horizontal
              height={220}
              hideHeader
            />
            <p className="mt-auto text-xs text-slate-400">
              Top performer: {topPerformer?.agent_name ?? "—"} | Avg:{" "}
              {rankBy === "avg_handle_time"
                ? formatDuration(avgSelected)
                : rankBy === "csat_avg"
                  ? avgSelected.toFixed(2)
                  : formatPercentValue(avgSelected)}{" "}
              | Std Dev: {stdDev.toFixed(2)}
            </p>
          </div>
        </section>
      </div>
    </DashboardShell>
  );
}
