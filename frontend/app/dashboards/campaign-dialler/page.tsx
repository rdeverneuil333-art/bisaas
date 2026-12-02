"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { DonutChart } from "@/components/charts/DonutChart";
import { DashboardShell, KpiTile } from "@/components/dashboards/DashboardShell";
import { EmptyState } from "@/components/ui/EmptyState";
import { apiClient } from "@/services/apiClient";
import { formatPercentValue, todayRangeIso } from "@/lib/dashboardUtils";
import { cn } from "@/lib/utils";

type Campaign = {
  campaign_id: string;
  name: string;
  status: string;
  campaign_type?: string;
  dial_mode?: string;
  start_date?: string;
  end_date?: string;
  target_list_size?: number;
};

function useCampaignDashboard(campaignId: string | null) {
  const range = todayRangeIso();
  return useQuery({
    queryKey: ["dash-campaign", campaignId],
    enabled: Boolean(campaignId),
    queryFn: async () => {
      const [perf, dispositions, agents] = await Promise.all([
        apiClient.get(`/campaigns/${campaignId}/performance`, { params: range }),
        apiClient.get(`/campaigns/${campaignId}/dispositions`, { params: range }),
        apiClient.get(`/campaigns/${campaignId}/agents`, { params: range }),
      ]);
      return {
        metrics: perf.data.metrics as Record<string, number>,
        dispositions: (dispositions.data.items ?? []) as {
          disposition_name: string;
          count: number;
          pct: number;
        }[],
        agents: (agents.data.items ?? []) as {
          agent_id: string;
          agent_name: string;
          total_dials: number;
          contacts_reached: number;
          contact_rate: number;
          right_party_contacts: number;
          conversion_rate: number | null;
        }[],
      };
    },
    refetchInterval: 30_000,
  });
}

export default function CampaignDiallerPage() {
  const { data: campaignsRes } = useQuery({
    queryKey: ["dash-active-campaigns"],
    queryFn: async () => {
      const { data } = await apiClient.get("/campaigns", { params: { status: "active" } });
      return (data.items ?? []) as Campaign[];
    },
    refetchInterval: 30_000,
  });

  const campaigns = campaignsRes ?? [];
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const activeId = selectedId ?? campaigns[0]?.campaign_id ?? null;
  const selectedCampaign = campaigns.find((c) => c.campaign_id === activeId);

  const { data: campaignData, isLoading } = useCampaignDashboard(activeId);

  const donutData = useMemo(() => {
    const items = campaignData?.dispositions ?? [];
    const top = items.slice(0, 6);
    const other = items.slice(6).reduce((s, i) => s + i.count, 0);
    const rows = top.map((d, i) => ({
      label: d.disposition_name,
      value: d.count,
      color: ["#38bdf8", "#34d399", "#fbbf24", "#f87171", "#a78bfa", "#fb7185"][i % 6],
    }));
    if (other > 0) rows.push({ label: "Other", value: other, color: "#64748b" });
    return rows;
  }, [campaignData?.dispositions]);

  const metrics = campaignData?.metrics ?? {};
  const contactsReached = Number(metrics.contacts_reached ?? 0);
  const targetSize = selectedCampaign?.target_list_size ?? 0;
  const penetration = targetSize > 0 ? (contactsReached / targetSize) * 100 : 0;
  const dialsPerHour = Number(metrics.dials_per_hour ?? 0);
  // Team contact rate weighted by dials: total contacts reached / total dials.
  const agentRows = campaignData?.agents ?? [];
  const teamDials = agentRows.reduce((s, a) => s + Number(a.total_dials ?? 0), 0);
  const teamContacts = agentRows.reduce((s, a) => s + Number(a.contacts_reached ?? 0), 0);
  const teamAvgContact = teamDials > 0 ? (teamContacts / teamDials) * 100 : 0;

  const headerExtra =
    campaigns.length > 1 ? (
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
    ) : selectedCampaign ? (
      <span className="ml-2 rounded bg-sky-500/20 px-2 py-0.5 text-[10px] text-sky-300">
        {selectedCampaign.status}
      </span>
    ) : null;

  if (campaigns.length === 0) {
    return (
      <DashboardShell title="Campaign Dialler" loginPath="/dashboards/campaign-dialler">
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
      title={`Campaign Dialler${selectedCampaign ? ` — ${selectedCampaign.name}` : ""}`}
      loginPath="/dashboards/campaign-dialler"
      headerExtra={headerExtra}
    >
      <div className="grid h-full min-h-0 gap-2 p-2" style={{ gridTemplateRows: "25% 45% 30%" }}>
        <section className="grid grid-cols-6 gap-2">
          <KpiTile label="Total Dials" value={String(Math.round(Number(metrics.total_dials ?? 0)))} />
          <KpiTile
            label="Contact Rate"
            value={formatPercentValue(Number(metrics.contact_rate ?? 0))}
            valueClassName={
              Number(metrics.contact_rate ?? 0) >= 30 ? "text-green-400" : "text-amber-400"
            }
          />
          <KpiTile
            label="Right Party Rate"
            value={formatPercentValue(Number(metrics.right_party_contact_rate ?? 0))}
          />
          <KpiTile
            label="Conversion Rate"
            value={
              metrics.conversion_rate != null
                ? formatPercentValue(Number(metrics.conversion_rate))
                : "—"
            }
          />
          <KpiTile label="Dials Per Hour" value={String(Math.round(dialsPerHour))} />
          <KpiTile
            label="List Penetration"
            value={formatPercentValue(Number(metrics.list_penetration ?? penetration))}
          />
        </section>

        <section className="grid min-h-0 grid-cols-2 gap-2">
          <div className="rounded-lg border border-white/10 bg-white/5 p-2">
            <DonutChart
              title="Outcome Breakdown"
              data={donutData}
              centerValue={String(
                donutData.reduce((s, d) => s + d.value, 0)
              )}
              centerLabel="Total"
              height={200}
              showPercentLabels
            />
          </div>
          <div className="flex flex-col justify-center rounded-lg border border-white/10 bg-white/5 p-4">
            <div className="flex items-center gap-2">
              <h3 className="font-semibold text-white">{selectedCampaign?.name}</h3>
              <span className="rounded bg-white/10 px-2 py-0.5 text-[10px] uppercase text-slate-300">
                {selectedCampaign?.dial_mode ?? selectedCampaign?.campaign_type ?? "manual"}
              </span>
            </div>
            <p className="mt-3 text-sm text-slate-300">
              {contactsReached.toLocaleString()} of {targetSize.toLocaleString()} contacts reached
            </p>
            <div className="mt-2 h-4 overflow-hidden rounded-full bg-white/10">
              <div
                className={cn(
                  "h-full rounded-full",
                  penetration > 75 ? "bg-green-400" : penetration > 40 ? "bg-amber-400" : "bg-red-400"
                )}
                style={{ width: `${Math.min(100, penetration)}%` }}
              />
            </div>
            <p className="mt-1 text-right text-xs text-slate-400">{penetration.toFixed(1)}% complete</p>
            <p className="mt-3 text-xs text-slate-400">
              Callbacks set: {Math.round(Number(metrics.callbacks_set ?? 0))}
            </p>
            <p className="text-xs text-slate-500">
              Started {selectedCampaign?.start_date ?? "—"} | Ends {selectedCampaign?.end_date ?? "—"}
            </p>
          </div>
        </section>

        <section className="min-h-0 overflow-auto rounded-lg border border-white/10 bg-white/5 p-2">
          <table className="w-full text-xs">
            <thead className="sticky top-0 bg-gray-900 text-slate-400">
              <tr>
                <th className="px-2 py-1 text-left">Agent</th>
                <th className="px-2 py-1 text-right">Dials</th>
                <th className="px-2 py-1 text-right">Contact Rate</th>
                <th className="px-2 py-1 text-right">RPC Rate</th>
                <th className="px-2 py-1 text-right">Conversion</th>
                <th className="px-2 py-1 text-right">Status</th>
              </tr>
            </thead>
            <tbody>
              {(campaignData?.agents ?? []).map((agent) => {
                // Same definition as the backend Right Party Contact Rate: RPC / contacts reached.
                const rpcRate =
                  agent.contacts_reached > 0
                    ? (agent.right_party_contacts / agent.contacts_reached) * 100
                    : 0;
                const aboveAvg = agent.contact_rate > teamAvgContact;
                const lowContact = agent.contact_rate < 30;
                return (
                  <tr
                    key={agent.agent_id}
                    className={cn(
                      "border-t border-white/5",
                      aboveAvg && "bg-green-500/5",
                      lowContact && "bg-red-500/5"
                    )}
                  >
                    <td className="px-2 py-1 text-white">{agent.agent_name}</td>
                    <td className="px-2 py-1 text-right">{agent.total_dials}</td>
                    <td className="px-2 py-1 text-right">{formatPercentValue(agent.contact_rate)}</td>
                    <td className="px-2 py-1 text-right">{formatPercentValue(rpcRate)}</td>
                    <td className="px-2 py-1 text-right">
                      {agent.conversion_rate != null
                        ? formatPercentValue(agent.conversion_rate)
                        : "—"}
                    </td>
                    <td className="px-2 py-1 text-right text-sky-400">On Campaign</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {isLoading && <p className="py-4 text-center text-slate-500">Loading campaign data…</p>}
        </section>
      </div>
    </DashboardShell>
  );
}
