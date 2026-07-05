"use client";

import { useEffect, useMemo } from "react";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { DonutChart } from "@/components/charts/DonutChart";
import { KPICard } from "@/components/widgets/KPICard";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { Skeleton } from "@/components/ui/Skeleton";
import { useUiStore } from "@/stores/uiStore";
import { buildFilterParams } from "@/hooks/useMetrics";
import { apiClient } from "@/services/apiClient";
import { formatDuration, formatPercent } from "@/lib/utils";

type Campaign = {
  campaign_id: string;
  name: string;
  campaign_type: string;
  status: string;
};

type Metrics = Record<string, number | null>;

type DispositionItem = { disposition_name: string; count: number; pct: number };

type AgentRow = {
  agent_id: string;
  agent_name: string;
  total_dials: number;
  contacts_reached: number;
  contact_rate: number;
  right_party_contacts: number;
  conversion_rate: number | null;
};

const DONUT_COLORS = ["#1A3A6B", "#2563eb", "#3b82f6", "#60a5fa", "#93c5fd", "#d97706", "#16a34a", "#cbd5e1"];

function StatusBadge({ status }: { status: string }) {
  const cls =
    status === "active"
      ? "bg-good/20 text-good"
      : status === "paused"
        ? "bg-warn/20 text-warn"
        : status === "completed"
          ? "bg-slate-200 text-slate-600 dark:bg-slate-700 dark:text-slate-300"
          : "bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400";
  return <span className={`rounded-full px-2 py-0.5 text-xs capitalize ${cls}`}>{status}</span>;
}

function NullKpiCard({ title, loading }: { title: string; loading?: boolean }) {
  if (loading) {
    return (
      <div className="rounded-lg border bg-white p-4 dark:bg-slate-900">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="mt-3 h-8 w-16" />
      </div>
    );
  }
  return (
    <div className="rounded-lg border-l-4 border-slate-200 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-900">
      <p className="text-sm text-slate-500">{title}</p>
      <p className="mt-2 text-2xl font-semibold text-slate-400">--</p>
    </div>
  );
}

export default function CampaignDetailPage() {
  const params = useParams();
  const campaignId = String(params.campaign_id ?? "");
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);
  const queryParams = buildFilterParams(dateRange, filters);

  const {
    data: campaign,
    isLoading: campaignLoading,
    isError: campaignError,
    refetch: refetchCampaign,
  } = useQuery({
    queryKey: ["campaign-detail", campaignId],
    queryFn: async () => {
      const { data } = await apiClient.get<Campaign>(`/campaigns/${campaignId}`);
      return data;
    },
    enabled: Boolean(campaignId),
  });

  const {
    data: performance,
    isLoading: perfLoading,
    isError: perfError,
    refetch: refetchPerf,
  } = useQuery({
    queryKey: ["campaign-performance", campaignId, dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get<{ metrics: Metrics }>(`/campaigns/${campaignId}/performance`, {
        params: queryParams,
      });
      return data.metrics;
    },
    enabled: Boolean(campaignId),
  });

  const {
    data: dispositions = [],
    isLoading: dispLoading,
    isError: dispError,
    refetch: refetchDisp,
  } = useQuery({
    queryKey: ["campaign-dispositions", campaignId, dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: DispositionItem[] }>(
        `/campaigns/${campaignId}/dispositions`,
        { params: queryParams }
      );
      return data.items ?? [];
    },
    enabled: Boolean(campaignId),
  });

  const {
    data: agents = [],
    isLoading: agentsLoading,
    isError: agentsError,
    refetch: refetchAgents,
  } = useQuery({
    queryKey: ["campaign-agents", campaignId, dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: AgentRow[] }>(`/campaigns/${campaignId}/agents`, {
        params: queryParams,
      });
      return data.items ?? [];
    },
    enabled: Boolean(campaignId),
  });

  useEffect(() => {
    setPageTitle(campaign?.name ?? "Campaign Detail");
  }, [setPageTitle, campaign?.name]);

  const donutData = useMemo(() => {
    const sorted = [...dispositions].sort((a, b) => b.count - a.count);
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
  }, [dispositions]);

  const agentTableRows = useMemo(
    () =>
      agents.map((a) => ({
        ...a,
        name: a.agent_name,
        contact_rate_display: formatPercent(a.contact_rate),
        rpc_rate_display: formatPercent(
          a.contacts_reached ? (a.right_party_contacts / a.contacts_reached) * 100 : 0
        ),
        conversion_rate_display: a.conversion_rate != null ? formatPercent(a.conversion_rate) : "--",
      })),
    [agents]
  );

  if (campaignError || perfError) {
    return (
      <ErrorCard
        message="Could not load campaign performance."
        onRetry={() => {
          void refetchCampaign();
          void refetchPerf();
        }}
      />
    );
  }

  const m = performance ?? {};

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center gap-3">
        {campaignLoading ? (
          <Skeleton className="h-8 w-48" />
        ) : (
          <>
            <h2 className="text-xl font-semibold">{campaign?.name}</h2>
            <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs capitalize text-brand-700 dark:bg-brand-900/30">
              {campaign?.campaign_type}
            </span>
            {campaign?.status && <StatusBadge status={campaign.status} />}
          </>
        )}
      </div>

      <section>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <KPICard title="Total Dials" value={Number(m.total_dials ?? 0)} loading={perfLoading} />
          <KPICard title="Contact Rate" value={Number(m.contact_rate ?? 0)} unit="percent" loading={perfLoading} />
          <KPICard
            title="Right Party Contact Rate"
            value={Number(m.right_party_contact_rate ?? 0)}
            unit="percent"
            loading={perfLoading}
          />
          {m.conversion_rate != null ? (
            <KPICard title="Conversion Rate" value={Number(m.conversion_rate)} unit="percent" loading={perfLoading} />
          ) : (
            <NullKpiCard title="Conversion Rate" loading={perfLoading} />
          )}
          <KPICard title="Dials Per Hour" value={Number(m.dials_per_hour ?? 0)} loading={perfLoading} />
          <KPICard title="Callbacks Set" value={Number(m.callbacks_set ?? 0)} loading={perfLoading} />
        </div>
      </section>

      <section className="space-y-4">
        <h3 className="text-lg font-semibold">Disposition Breakdown</h3>
        {dispError ? (
          <ErrorCard message="Could not load dispositions." onRetry={() => void refetchDisp()} />
        ) : dispLoading ? (
          <Skeleton className="h-[280px] w-full" />
        ) : (
          <>
            <div className="rounded-lg border bg-white p-4 dark:bg-slate-900">
              <DonutChart title="Dispositions" data={donutData} height={240} showPercentLabels />
            </div>
            <DataTable
              columns={[
                { key: "disposition_name", label: "Disposition Name", sortable: true },
                { key: "count", label: "Count", sortable: true },
                { key: "pct", label: "% of Total", sortable: true, render: (r) => `${r.pct}%` },
              ]}
              data={dispositions}
              exportable
            />
          </>
        )}
      </section>

      <section className="space-y-4">
        <h3 className="text-lg font-semibold">Agent Performance</h3>
        {agentsError ? (
          <ErrorCard message="Could not load agent stats." onRetry={() => void refetchAgents()} />
        ) : (
          <DataTable
            columns={[
              { key: "name", label: "Agent Name", sortable: true },
              { key: "total_dials", label: "Total Dials", sortable: true },
              { key: "contact_rate_display", label: "Contact Rate", sortable: true },
              { key: "rpc_rate_display", label: "RPC Rate", sortable: true },
              { key: "conversion_rate_display", label: "Conversion Rate", sortable: true },
            ]}
            data={agentTableRows}
            loading={agentsLoading}
            exportable
          />
        )}
      </section>
    </div>
  );
}
