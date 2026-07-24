"use client";

import { useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Filter, PhoneOutgoing } from "lucide-react";
import { KPICard } from "@/components/widgets/KPICard";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { GlassCard } from "@/components/ui/GlassCard";
import { Skeleton } from "@/components/ui/Skeleton";
import { SlicerBar } from "@/components/slicers/SlicerBar";
import { useUiStore } from "@/stores/uiStore";
import { buildFilterParams } from "@/hooks/useMetrics";
import { usePageSlicers } from "@/hooks/usePageSlicers";
import { CAMPAIGN_STATUS_OPTIONS, CAMPAIGN_TYPE_OPTIONS } from "@/lib/slicerFilters";
import { apiClient } from "@/services/apiClient";
import { formatDuration, formatPercent } from "@/lib/utils";

type CampaignRow = {
  campaign_id: string;
  name: string;
  campaign_type: string;
  status: string;
  total_dials?: number;
  contact_rate?: number;
  right_party_contact_rate?: number;
  conversion_rate?: number | null;
  avg_outbound_handle_time?: number;
};

type OverviewMetrics = {
  total_dials?: number;
  contact_rate?: number;
  right_party_contact_rate?: number;
  conversion_rate?: number | null;
  dials_per_hour?: number;
  callbacks_set?: number;
};

const SLICER_KEYS = ["status", "campaign_type"] as const;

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
      <GlassCard glassSize="sm" className="p-4">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="mt-3 h-8 w-16" />
      </GlassCard>
    );
  }
  return (
    <GlassCard glassSize="sm" className="border-l-4 border-slate-200 p-4 shadow-sm dark:border-slate-700">
      <p className="text-sm text-slate-500">{title}</p>
      <p className="mt-2 text-2xl font-semibold text-slate-400">--</p>
    </GlassCard>
  );
}

export default function OutboundPage() {
  const router = useRouter();
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);
  const baseParams = buildFilterParams(dateRange, filters);

  const { values, setSlicerValue, clearAll, toApiParams, hasActiveSlicers } = usePageSlicers(
    [...SLICER_KEYS],
    {
      defaults: { status: ["active"] },
      apiKeys: ["status"],
    }
  );

  const status = toApiParams().status?.[0];
  const typeFilter = values.campaign_type ?? [];

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["campaigns-outbound", dateRange, filters, status],
    queryFn: async () => {
      const { data: res } = await apiClient.get<{ items: CampaignRow[]; overview?: OverviewMetrics }>(
        "/campaigns",
        {
          params: {
            ...baseParams,
            ...(status ? { status } : {}),
          },
        }
      );
      return res;
    },
    refetchInterval: 30_000,
  });

  useEffect(() => setPageTitle("Outbound Performance"), [setPageTitle]);

  const overview = data?.overview;

  const tableRows = useMemo(() => {
    let rows = (data?.items ?? []).map((row) => ({
      ...row,
      contact_rate_display: row.contact_rate != null ? formatPercent(row.contact_rate) : "—",
      rpc_rate_display:
        row.right_party_contact_rate != null ? formatPercent(row.right_party_contact_rate) : "—",
      conversion_rate_display:
        row.conversion_rate != null ? formatPercent(row.conversion_rate) : "--",
      avg_handle_display:
        row.avg_outbound_handle_time != null
          ? formatDuration(row.avg_outbound_handle_time)
          : "—",
    }));
    if (typeFilter.length) {
      rows = rows.filter((row) => typeFilter.includes(row.campaign_type));
    }
    return rows;
  }, [data?.items, typeFilter]);

  const slicerConfigs = useMemo(
    () => [
      {
        key: "status",
        label: "Status",
        type: "single-select" as const,
        icon: <Filter className="h-3.5 w-3.5" />,
        options: [...CAMPAIGN_STATUS_OPTIONS],
      },
      {
        key: "campaign_type",
        label: "Type",
        type: "multi-select" as const,
        icon: <PhoneOutgoing className="h-3.5 w-3.5" />,
        options: [...CAMPAIGN_TYPE_OPTIONS],
      },
    ],
    []
  );

  if (isError) {
    return <ErrorCard message="Could not load outbound campaigns." onRetry={() => void refetch()} />;
  }

  return (
    <div className="space-y-6">
      <SlicerBar
        slicers={slicerConfigs}
        values={values}
        onChange={setSlicerValue}
        onClear={clearAll}
        className="-mx-5 mb-0 md:-mx-8"
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <KPICard title="Total Dials" value={Number(overview?.total_dials ?? 0)} loading={isLoading} />
        <KPICard
          title="Contact Rate"
          value={Number(overview?.contact_rate ?? 0)}
          unit="percent"
          loading={isLoading}
        />
        <KPICard
          title="Right Party Contact Rate"
          value={Number(overview?.right_party_contact_rate ?? 0)}
          unit="percent"
          loading={isLoading}
        />
        {overview?.conversion_rate != null ? (
          <KPICard
            title="Conversion Rate"
            value={Number(overview.conversion_rate)}
            unit="percent"
            loading={isLoading}
          />
        ) : (
          <NullKpiCard title="Conversion Rate" loading={isLoading} />
        )}
        <KPICard
          title="Dials Per Hour"
          value={Number(overview?.dials_per_hour ?? 0)}
          loading={isLoading}
        />
        <KPICard title="Callbacks Set" value={Number(overview?.callbacks_set ?? 0)} loading={isLoading} />
      </div>

      {hasActiveSlicers && !isLoading && tableRows.length === 0 ? (
        <EmptyState
          title="No data for selected filters"
          description="Try adjusting your slicers or clear filters to see results."
        />
      ) : isLoading ? (
        <div className="space-y-2 rounded-lg border p-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-10 w-full" />
          ))}
        </div>
      ) : (
        <DataTable
          columns={[
            { key: "name", label: "Campaign Name", sortable: true },
            { key: "campaign_type", label: "Type", sortable: true },
            {
              key: "status",
              label: "Status",
              sortable: true,
              render: (r) => <StatusBadge status={String(r.status)} />,
            },
            { key: "total_dials", label: "Dials", sortable: true },
            { key: "contact_rate_display", label: "Contact Rate", sortable: true },
            { key: "rpc_rate_display", label: "RPC Rate", sortable: true },
            { key: "conversion_rate_display", label: "Conversion Rate", sortable: true },
            { key: "avg_handle_display", label: "Avg Handle Time", sortable: true },
          ]}
          data={tableRows}
          onRowClick={(row) => router.push(`/dashboard/outbound/${String(row.campaign_id)}`)}
          exportable
        />
      )}
    </div>
  );
}
