"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { ExternalLink, FileText, RefreshCw } from "lucide-react";
import { ReportResultsPanel } from "@/components/reports/ReportResultsPanel";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { Button } from "@/components/ui/Button";
import { apiClient } from "@/services/apiClient";
import { getAccessTokenFromCookie } from "@/lib/authCookies";
import { formatDateRangeLabel } from "@/lib/dateRangeUtils";
import { isTokenValid } from "@/lib/dashboardUtils";
import {
  canExportReports,
  downloadReportExport,
  metricMapsFromCatalog,
} from "@/lib/reportUtils";
import { useAuthStore } from "@/stores/authStore";
import { useTenantStore } from "@/stores/tenantStore";
import type { ChartConfig, MetricCatalogResponse, ReportConfig, ReportDisplayMode } from "@/types/reports";

type ReportViewResponse = {
  report_id: string;
  name: string;
  description?: string;
  config: ReportConfig;
  data: Record<string, unknown>[];
  chart_config: ChartConfig | null;
  generated_at: string;
};

function ReportViewContent({ reportId }: { reportId: string }) {
  const userRole = useAuthStore((s) => s.user?.role);
  const tenant = useTenantStore((s) => s.tenant);
  const canExport = canExportReports(userRole);

  const {
    data: catalog,
  } = useQuery({
    queryKey: ["metrics-catalog"],
    queryFn: async () => {
      const { data } = await apiClient.get<MetricCatalogResponse>("/metrics/catalog");
      return data;
    },
  });

  const {
    data: reportView,
    isLoading,
    isError,
    error,
    refetch,
    isFetching,
  } = useQuery({
    queryKey: ["report-view", reportId],
    queryFn: async () => {
      const { data } = await apiClient.get<ReportViewResponse>(`/reports/${reportId}/view`);
      return data;
    },
  });

  const metricMaps = useMemo(
    () => metricMapsFromCatalog(catalog?.categories),
    [catalog]
  );
  const reportMetricIds = reportView?.config?.metrics ?? [];

  const displayMode: ReportDisplayMode = reportView?.config?.display_mode ?? "both";
  const dateRangeLabel = reportView?.config?.date_range
    ? formatDateRangeLabel(reportView.config.date_range.date_from, reportView.config.date_range.date_to)
    : null;

  const exportReport = useCallback(
    async (format: "csv" | "xlsx" | "pdf") => {
      try {
        await downloadReportExport(reportId, reportView?.name ?? "report", format);
        toast.success(`Exported as ${format.toUpperCase()}`);
      } catch (e) {
        toast.error(e instanceof Error ? e.message : "Export failed");
      }
    },
    [reportId, reportView?.name]
  );

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900 dark:bg-brand-950 dark:text-white">
      <header className="border-b border-slate-200 bg-white px-6 py-5 dark:border-white/10 dark:bg-brand-900/40">
        <div className="mx-auto flex max-w-7xl flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 items-start gap-4">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-100 dark:bg-white/10">
              <FileText className="h-5 w-5 text-brand-700 dark:text-accent" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-semibold uppercase tracking-widest text-slate-500">
                Historical Report
              </p>
              <h1 className="font-display truncate text-2xl font-semibold tracking-tight">
                {reportView?.name ?? "Report"}
              </h1>
              <p className="mt-1 text-sm text-slate-500">
                {tenant?.name ?? "Contact Centre"}
                {dateRangeLabel ? ` · ${dateRangeLabel}` : ""}
                {reportView?.generated_at
                  ? ` · Generated ${new Date(reportView.generated_at).toLocaleString()}`
                  : ""}
              </p>
              {reportView?.description ? (
                <p className="mt-2 max-w-3xl text-sm text-slate-600 dark:text-slate-300">
                  {reportView.description}
                </p>
              ) : null}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void refetch()}
              disabled={isFetching}
              className="gap-1.5"
            >
              <RefreshCw className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => window.open(`/dashboard/reports`, "_self")}
              className="gap-1.5"
            >
              <ExternalLink className="h-4 w-4" />
              Open Builder
            </Button>
            {canExport ? (
              <>
                <Button variant="secondary" size="sm" onClick={() => void exportReport("csv")}>
                  CSV
                </Button>
                <Button variant="secondary" size="sm" onClick={() => void exportReport("xlsx")}>
                  XLSX
                </Button>
                <Button variant="secondary" size="sm" onClick={() => void exportReport("pdf")}>
                  PDF
                </Button>
              </>
            ) : null}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-6">
        {isLoading && (
          <div className="flex items-center justify-center gap-3 py-24 text-slate-500">
            <div className="h-8 w-8 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
            <p>Generating report…</p>
          </div>
        )}
        {isError && (
          <ErrorCard
            message={error instanceof Error ? error.message : "Could not load report."}
            onRetry={() => void refetch()}
          />
        )}
        {reportView && !isLoading && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-white/10 dark:bg-brand-900/30">
            <ReportResultsPanel
              rows={reportView.data ?? []}
              chartConfig={reportView.chart_config}
              displayMode={displayMode}
              metricMaps={metricMaps}
              reportMetricIds={reportMetricIds}
              reportName={reportView.name}
              reportId={reportId}
              reportConfig={reportView.config}
            />
        {(reportView.data?.length ?? 0) === 0 && !isLoading && (
              <p className="py-8 text-center text-sm text-slate-500">No data returned for this report.</p>
            )}
          </div>
        )}
      </main>
    </div>
  );
}

export default function ReportViewPage() {
  const router = useRouter();
  const params = useParams();
  const reportId = String(params.reportId ?? "");
  const setTenant = useTenantStore((s) => s.setTenant);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const token = getAccessTokenFromCookie();
    if (!isTokenValid(token)) {
      router.replace(`/login?next=/reports/${reportId}`);
      return;
    }

    if (token && useAuthStore.getState().accessToken !== token) {
      useAuthStore.setState({ accessToken: token });
    }

    void (async () => {
      try {
        const { data } = await apiClient.get("/auth/me");
        if (data.tenant?.name || data.user?.tenant_id) {
          setTenant({
            tenant_id: data.user.tenant_id,
            name: data.tenant?.name ?? "Contact Centre",
            timezone: data.tenant?.timezone ?? "UTC",
          });
        }
        if (data.user) {
          useAuthStore.setState({ user: data.user });
        }
        setReady(true);
      } catch {
        router.replace(`/login?next=/reports/${reportId}`);
      }
    })();
  }, [router, setTenant, reportId]);

  if (!ready) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-brand-950 text-slate-400">
        <div className="h-10 w-10 animate-spin rounded-full border-2 border-accent border-t-transparent" />
        <p className="text-sm">Loading report…</p>
      </div>
    );
  }

  return <ReportViewContent reportId={reportId} />;
}
