"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { DonutChart } from "@/components/charts/DonutChart";
import { LineChart } from "@/components/charts/LineChart";
import { DashboardShell, KpiTile } from "@/components/dashboards/DashboardShell";
import { EmptyState } from "@/components/ui/EmptyState";
import { apiClient } from "@/services/apiClient";
import { agentInitials, formatPercentValue, todayRangeIso } from "@/lib/dashboardUtils";
import { cn } from "@/lib/utils";

type RankTab = "dials" | "contact_rate" | "rpc_rate" | "conversion_rate";

type Campaign = { campaign_id: string; name: string };

export default function OutboundPerformancePage() {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [rankBy, setRankBy] = useState<RankTab>("dials");
  const range = todayRangeIso();

  const { data: campaigns = [] } = useQuery({
    queryKey: ["dash-outbound-campaigns"],
    queryFn: async () => {
      const { data } = await apiClient.get("/campaigns", { params: { status: "active" } });
      return (data.items ?? []) as Campaign[];
    },
    refetchInterval: 30_000,
  });

  const activeId = selectedId ?? campaigns[0]?.campaign_id ?? null;

  const { data: bundle } = useQuery({
    queryKey: ["dash-outbound-bundle", activeId],
    enabled: Boolean(activeId),
    queryFn: async () => {
      const [perf, agents, dispositions, trend] = await Promise.all([
        apiClient.get(`/campaigns/${activeId}/performance`, { params: range }),
        apiClient.get(`/campaigns/${activeId}/agents`, { params: range }),
        apiClient.get(`/campaigns/${activeId}/dispositions`, { params: range }),
        apiClient.get("/metrics/trend", {
          params: { metric: "volume", interval: "hour", ...range },
        }),
      ]);
      return {
        metrics: perf.data.metrics as Record<string, number>,
        agents: (agents.data.items ?? []) as {
          agent_id: string;
          agent_name: string;
          total_dials: number;
          contacts_reached: number;
          contact_rate: number;
          right_party_contacts: number;
          conversion_rate: number | null;
        }[],
        dispositions: (dispositions.data.items ?? []) as {
          disposition_name: string;
          count: number;
        }[],
        trend: (trend.data as { timestamp?: string; key?: string; value: number }[]).map((r) => ({
          timestamp: String(r.timestamp ?? r.key ?? "").slice(11, 16),
          value: Number(r.value ?? 0),
        })),
      };
    },
    refetchInterval: 30_000,
  });

  const metrics = bundle?.metrics ?? {};
  const agents = bundle?.agents ?? [];
  const maxDials = Math.max(...agents.map((a) => a.total_dials), 1);
  // Team contact rate weighted by dials: total contacts reached / total dials.
  const teamDials = agents.reduce((s, a) => s + Number(a.total_dials ?? 0), 0);
  const teamContacts = agents.reduce((s, a) => s + Number(a.contacts_reached ?? 0), 0);
  const teamContactAvg = teamDials > 0 ? (teamContacts / teamDials) * 100 : 0;
  // Same definition as the backend Right Party Contact Rate: RPC / contacts reached.
  const rpcRateOf = (a: { right_party_contacts: number; contacts_reached: number }) =>
    a.contacts_reached > 0 ? (a.right_party_contacts / a.contacts_reached) * 100 : 0;

  const ranked = useMemo(() => {
    return [...agents].sort((a, b) => {
      if (rankBy === "dials") return b.total_dials - a.total_dials;
      if (rankBy === "contact_rate") return b.contact_rate - a.contact_rate;
      if (rankBy === "rpc_rate") {
        return rpcRateOf(b) - rpcRateOf(a);
      }
      return (b.conversion_rate ?? 0) - (a.conversion_rate ?? 0);
    });
  }, [agents, rankBy]);

  const donutData = useMemo(
    () =>
      (bundle?.dispositions ?? []).slice(0, 8).map((d, i) => ({
        label: d.disposition_name,
        value: d.count,
        color: ["#38bdf8", "#34d399", "#a78bfa", "#fbbf24", "#f87171", "#64748b"][i % 6],
      })),
    [bundle?.dispositions]
  );

  const headerExtra = campaigns.length > 0 && (
    <select
      value={activeId ?? ""}
      onChange={(e) => setSelectedId(e.target.value)}
      className="ml-2 rounded border border-white/10 bg-gray-900 px-2 py-0.5 text-xs text-white"
    >
      {campaigns.map((c) => (
        <option key={c.campaign_id} value={c.campaign_id}>
          {c.name}
        </option>
      ))}
    </select>
  );

  if (campaigns.length === 0) {
    return (
      <DashboardShell title="Outbound Performance" loginPath="/dashboards/outbound-performance">
        <div className="flex h-full items-center justify-center p-8">
          <div className="max-w-md text-center">
            <EmptyState
              title="No active campaigns"
              description="Start a campaign in Outbound > Campaigns"
            />
            <Link
              href="/dashboard/outbound"
              className="mt-4 inline-block rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500"
            >
              Go to Outbound
            </Link>
          </div>
        </div>
      </DashboardShell>
    );
  }

  return (
    <DashboardShell
      title="Outbound Performance"
      loginPath="/dashboards/outbound-performance"
      headerExtra={headerExtra}
    >
      <div className="grid h-full min-h-0 grid-rows-[20%_55%_25%] gap-2 p-2">
        <section className="grid grid-cols-5 gap-2">
          <KpiTile
            label="Team Total Dials"
            value={agents.reduce((s, a) => s + a.total_dials, 0).toLocaleString()}
          />
          <KpiTile
            label="Team Contact Rate"
            value={formatPercentValue(Number(metrics.contact_rate ?? 0))}
          />
          <KpiTile
            label="Team RPC Rate"
            value={formatPercentValue(Number(metrics.right_party_contact_rate ?? 0))}
          />
          <KpiTile
            label="Team Conversion Rate"
            value={
              metrics.conversion_rate != null
                ? formatPercentValue(Number(metrics.conversion_rate))
                : "—"
            }
          />
          <KpiTile label="Team Dials Per Hour" value={String(Math.round(Number(metrics.dials_per_hour ?? 0)))} />
        </section>

        <section className="flex min-h-0 flex-col overflow-hidden rounded-lg border border-white/10 bg-white/5 p-2">
          <div className="mb-2 flex gap-2">
            {(
              [
                ["dials", "Dials"],
                ["contact_rate", "Contact Rate"],
                ["rpc_rate", "RPC Rate"],
                ["conversion_rate", "Conversion Rate"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setRankBy(id)}
                className={cn(
                  "rounded px-2 py-1 text-xs",
                  rankBy === id ? "bg-sky-500/30 text-sky-300" : "bg-white/5 text-slate-400"
                )}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="min-h-0 flex-1 overflow-auto space-y-2">
            {ranked.map((agent, idx) => {
              const rpcRate = rpcRateOf(agent);
              const inactive = agent.total_dials === 0;
              const belowAvg = agent.contact_rate < teamContactAvg;
              return (
                <div
                  key={agent.agent_id}
                  className={cn(
                    "rounded border border-white/5 px-2 py-2",
                    belowAvg && "border-l-4 border-l-amber-400",
                    inactive && "border-l-4 border-l-red-400"
                  )}
                >
                  <div className="mb-1 flex items-center gap-2">
                    <span className="w-6 text-xs text-slate-500">{idx + 1}</span>
                    <div className="flex h-7 w-7 items-center justify-center rounded-full bg-purple-500/20 text-[10px] font-bold">
                      {agentInitials(agent.agent_name)}
                    </div>
                    <span className="text-sm font-medium text-white">{agent.agent_name}</span>
                    {inactive && (
                      <span className="text-[10px] font-bold text-red-400">INACTIVE</span>
                    )}
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-[10px]">
                    <div>
                      <p className="text-slate-500">Dials</p>
                      <div className="mt-0.5 h-2 rounded-full bg-white/10">
                        <div
                          className="h-full rounded-full bg-sky-400"
                          style={{ width: `${(agent.total_dials / maxDials) * 100}%` }}
                        />
                      </div>
                      <p className="text-white">{agent.total_dials}</p>
                    </div>
                    <div>
                      <p className="text-slate-500">Contact</p>
                      <div className="mt-0.5 h-2 rounded-full bg-white/10">
                        <div
                          className="h-full rounded-full bg-green-400"
                          style={{ width: `${agent.contact_rate}%` }}
                        />
                      </div>
                      <p className="text-white">{formatPercentValue(agent.contact_rate)}</p>
                    </div>
                    <div>
                      <p className="text-slate-500">Conversion</p>
                      <div className="mt-0.5 h-2 rounded-full bg-white/10">
                        <div
                          className="h-full rounded-full bg-purple-400"
                          style={{ width: `${agent.conversion_rate ?? 0}%` }}
                        />
                      </div>
                      <p className="text-white">
                        {agent.conversion_rate != null
                          ? formatPercentValue(agent.conversion_rate)
                          : "—"}
                      </p>
                    </div>
                  </div>
                  <p className="mt-1 text-[9px] text-slate-500">RPC: {formatPercentValue(rpcRate)}</p>
                </div>
              );
            })}
          </div>
        </section>

        <section className="grid min-h-0 grid-cols-2 gap-2">
          <div className="rounded-lg border border-white/10 bg-white/5 p-2">
            <h3 className="mb-1 text-xs font-semibold text-white">Dials Per Hour — Today</h3>
            <LineChart title="" data={bundle?.trend ?? []} height={140} hideHeader />
          </div>
          <div className="rounded-lg border border-white/10 bg-white/5 p-2">
            <DonutChart
              title="Outcome Distribution"
              data={donutData}
              height={140}
              centerValue={String(donutData.reduce((s, d) => s + d.value, 0))}
              centerLabel="Total"
            />
          </div>
        </section>
      </div>
    </DashboardShell>
  );
}
