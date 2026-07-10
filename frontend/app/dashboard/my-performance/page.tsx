"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { KPICard } from "@/components/widgets/KPICard";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuthStore } from "@/stores/authStore";
import { useUiStore } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";
import { KPI_THRESHOLDS } from "@/lib/periodCompare";
import { cn, formatDuration, formatInTenantTimezone } from "@/lib/utils";
import { useTenantStore } from "@/stores/tenantStore";
import { isAxiosError } from "axios";

type DatePreset = "today" | "yesterday" | "last7" | "last30";

type MyPerformanceResponse = {
  agent_id: string;
  agent_name: string;
  period: { date_from: string; date_to: string };
  kpis: Record<string, number>;
  recent_interactions: {
    interaction_id: string;
    started_at: string | null;
    queue_name: string | null;
    channel: string;
    duration_seconds: number | null;
    disposition_name: string | null;
    csat_score: number | null;
    abandoned: boolean;
  }[];
};

const PRESETS: { id: DatePreset; label: string }[] = [
  { id: "today", label: "Today" },
  { id: "yesterday", label: "Yesterday" },
  { id: "last7", label: "Last 7 days" },
  { id: "last30", label: "Last 30 days" },
];

function startOfUtcDay(d: Date): Date {
  return new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()));
}

function presetToRange(preset: DatePreset): { from: string; to: string } {
  const now = new Date();
  const todayStart = startOfUtcDay(now);
  let from = todayStart;
  let to = new Date(todayStart);
  to.setUTCDate(to.getUTCDate() + 1);

  if (preset === "yesterday") {
    from = new Date(todayStart);
    from.setUTCDate(from.getUTCDate() - 1);
    to = new Date(todayStart);
  } else if (preset === "last7") {
    from = new Date(todayStart);
    from.setUTCDate(from.getUTCDate() - 6);
  } else if (preset === "last30") {
    from = new Date(todayStart);
    from.setUTCDate(from.getUTCDate() - 29);
  }

  return { from: from.toISOString(), to: to.toISOString() };
}

export default function MyPerformancePage() {
  const user = useAuthStore((s) => s.user);
  const timezone = useTenantStore((s) => s.tenant?.timezone ?? "UTC");
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const [preset, setPreset] = useState<DatePreset>("today");
  const range = useMemo(() => presetToRange(preset), [preset]);

  useEffect(() => setPageTitle("My Performance"), [setPageTitle]);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["my-performance", range],
    enabled: user?.role === "agent",
    queryFn: async () => {
      const { data: res } = await apiClient.get<MyPerformanceResponse>("/metrics/my-performance", {
        params: { date_from: range.from, date_to: range.to },
      });
      return res;
    },
  });

  if (user?.role !== "agent") {
    return (
      <p className="text-slate-600 dark:text-slate-400">This page is only available to agent accounts.</p>
    );
  }

  const isNotLinked =
    isError && isAxiosError(error) && error.response?.status === 404;

  if (isNotLinked) {
    return (
      <ErrorCard
        message="No agent profile is linked to your user account. Ask an administrator to set your Agent ID."
        onRetry={() => void refetch()}
      />
    );
  }

  if (isError && !isNotLinked) {
    return (
      <ErrorCard
        message={error instanceof Error ? error.message : "Could not load your performance data."}
        onRetry={() => void refetch()}
      />
    );
  }

  const kpis = data?.kpis ?? {};
  const tableRows = (data?.recent_interactions ?? []).map((row) => ({
    time: row.started_at ? formatInTenantTimezone(row.started_at, timezone, "dd MMM HH:mm") : "—",
    queue: row.queue_name ?? "—",
    channel: row.channel,
    duration: row.duration_seconds != null ? formatDuration(row.duration_seconds) : "—",
    disposition: row.disposition_name ?? "--",
    csat: row.csat_score != null ? String(row.csat_score) : "--",
    outcome: row.abandoned ? "Abandoned" : "Completed",
    outcomeClass: row.abandoned ? "text-critical" : "text-good",
  }));

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm text-slate-500">Hi {user.full_name ?? user.email}</p>
        <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Date range">
          {PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setPreset(p.id)}
              className={cn(
                "rounded-lg border px-3 py-1.5 text-sm focus-visible:ring-2 focus-visible:ring-brand-500",
                preset === p.id
                  ? "border-brand-600 bg-brand-50 text-brand-700 dark:bg-brand-900/30"
                  : "border-slate-200 dark:border-slate-700"
              )}
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full" />
          ))}
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KPICard
            title="Calls Handled"
            value={Number(kpis.total_interactions ?? 0)}
            unit="count"
            threshold={KPI_THRESHOLDS.total_interactions}
          />
          <KPICard
            title="Avg Handle Time"
            value={Number(kpis.avg_handle_time ?? 0)}
            unit="seconds"
            threshold={KPI_THRESHOLDS.avg_handle_time}
          />
          <KPICard title="Avg Talk Time" value={Number(kpis.avg_talk_time ?? 0)} unit="seconds" />
          <KPICard title="Avg Wrap Time" value={Number(kpis.avg_wrap_time ?? 0)} unit="seconds" />
          <KPICard
            title="FCR Rate"
            value={Number(kpis.fcr_rate ?? 0)}
            unit="percent"
            threshold={KPI_THRESHOLDS.fcr_rate}
          />
          <KPICard
            title="CSAT Score"
            value={Number(kpis.csat_avg ?? 0)}
            unit="score"
            threshold={KPI_THRESHOLDS.csat_avg}
          />
          <KPICard title="Transfer Rate" value={Number(kpis.transfer_rate ?? 0)} unit="percent" />
          <KPICard
            title="Abandon Rate"
            value={Number(kpis.abandon_rate ?? 0)}
            unit="percent"
            threshold={KPI_THRESHOLDS.abandon_rate}
          />
        </div>
      )}

      <section>
        <h2 className="mb-3 text-lg font-semibold">Recent Interactions</h2>
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-10 w-full" />
            ))}
          </div>
        ) : (
          <DataTable
            columns={[
              { key: "time", label: "Time" },
              { key: "queue", label: "Queue" },
              { key: "channel", label: "Channel" },
              { key: "duration", label: "Duration" },
              { key: "disposition", label: "Disposition" },
              { key: "csat", label: "CSAT" },
              {
                key: "outcome",
                label: "Outcome",
                render: (r) => <span className={String(r.outcomeClass)}>{String(r.outcome)}</span>,
              },
            ]}
            data={tableRows}
            searchable={false}
            exportable={false}
            pagination={false}
          />
        )}
      </section>
    </div>
  );
}
