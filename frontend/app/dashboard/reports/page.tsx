"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { ReportChartCard } from "@/components/reports/ReportChartCard";
import type { ChartConfig } from "@/types/reports";
import { useUiStore } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";

const METRIC_GROUPS: Record<string, string[]> = {
  Volume: ["total_interactions", "calls_offered", "calls_answered"],
  Time: ["avg_handle_time", "avg_speed_of_answer", "handle_time_distribution"],
  Queue: ["abandon_rate", "service_level"],
  Agent: ["throughput_per_hour", "transfer_rate"],
  Customer: ["csat_avg", "fcr_rate", "nps_avg", "csat_distribution"],
};

type SavedReport = {
  report_id: string;
  name: string;
  config?: {
    metrics?: string[];
    group_by?: string | null;
    date_range?: { date_from: string; date_to: string };
  };
};

function reportConfig(
  metrics: string[],
  groupBy: string,
  dateRange: { from: string; to: string }
) {
  return {
    metrics,
    group_by: groupBy === "summary" ? null : groupBy,
    date_range: { date_from: dateRange.from, date_to: dateRange.to },
  };
}

export default function ReportsPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const qc = useQueryClient();
  const [metrics, setMetrics] = useState<string[]>([]);
  const [groupBy, setGroupBy] = useState("agent");
  const [reportName, setReportName] = useState("");
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);
  const [preview, setPreview] = useState<Record<string, unknown>[]>([]);
  const [chartConfig, setChartConfig] = useState<ChartConfig | null>(null);
  const [hasRun, setHasRun] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const { data: saved = [], isError, refetch } = useQuery({
    queryKey: ["saved-reports"],
    queryFn: async () => {
      const { data } = await apiClient.get("/reports");
      return (data.items ?? []) as SavedReport[];
    },
  });

  useEffect(() => setPageTitle("Report Builder"), [setPageTitle]);

  const loadReport = (r: SavedReport) => {
    setSelectedReportId(r.report_id);
    setReportName(r.name);
    setMetrics(r.config?.metrics ?? []);
    setGroupBy(r.config?.group_by == null ? "summary" : (r.config?.group_by ?? "agent"));
    setPreview([]);
    setChartConfig(null);
    setHasRun(false);
    setRunError(null);
  };

  const ensureReportId = async (): Promise<string> => {
    if (selectedReportId) {
      await apiClient.put(`/reports/${selectedReportId}`, {
        name: reportName || "Untitled Report",
        config: reportConfig(metrics, groupBy, dateRange),
      });
      return selectedReportId;
    }
    if (!reportName.trim()) {
      throw new Error("Enter a report name before saving or running.");
    }
    const { data } = await apiClient.post("/reports", {
      name: reportName.trim(),
      config: reportConfig(metrics, groupBy, dateRange),
    });
    const id = data.report_id as string;
    setSelectedReportId(id);
    void qc.invalidateQueries({ queryKey: ["saved-reports"] });
    return id;
  };

  const runReport = async () => {
    if (metrics.length === 0) {
      toast.error("Select at least one metric.");
      return;
    }
    setRunning(true);
    setRunError(null);
    setChartConfig(null);
    try {
      const id = await ensureReportId();
      const { data } = await apiClient.post(`/reports/${id}/run`);
      const rows = data.data ?? data.rows ?? [];
      setPreview(Array.isArray(rows) ? rows.slice(0, 50) : []);
      setChartConfig((data.chart_config as ChartConfig) ?? null);
      setHasRun(true);
      toast.success("Report preview ready.");
    } catch (e) {
      setRunError(e instanceof Error ? e.message : "Failed to run report");
      setPreview([]);
      setChartConfig(null);
      setHasRun(false);
    } finally {
      setRunning(false);
    }
  };

  const saveReport = async () => {
    try {
      await ensureReportId();
      toast.success("Report saved.");
      void qc.invalidateQueries({ queryKey: ["saved-reports"] });
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save report");
    }
  };

  const exportReport = async (format: "csv" | "xlsx" | "pdf") => {
    try {
      const id = await ensureReportId();
      const res = await apiClient.get(`/reports/${id}/export`, {
        params: { format },
        responseType: "blob",
      });
      const blob = res.data as Blob;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${reportName || "report"}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
      toast.success(`Exported as ${format.toUpperCase()}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Export failed");
    }
  };

  if (isError) {
    return (
      <div className="p-6">
        <ErrorCard message="Could not load saved reports." onRetry={() => void refetch()} />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6 lg:flex-row">
      <aside className="w-full shrink-0 rounded-lg border p-3 lg:w-56">
        <h3 className="mb-2 text-sm font-semibold">Saved Reports</h3>
        <ul className="space-y-1 text-sm">
          {saved.map((r) => (
            <li key={r.report_id}>
              <button
                type="button"
                onClick={() => loadReport(r)}
                className={`w-full rounded px-2 py-1 text-left hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-800 ${
                  selectedReportId === r.report_id ? "bg-brand-50 dark:bg-brand-900/30" : ""
                }`}
                aria-label={`Load saved report ${r.name}`}
              >
                {r.name}
              </button>
            </li>
          ))}
          {saved.length === 0 && <li className="text-slate-500">No saved reports yet</li>}
        </ul>
      </aside>
      <div className="min-w-0 flex-1 space-y-6">
        <section className="rounded-lg border p-4">
          <h3 className="font-medium">Step 1 — Metrics</h3>
          <div className="mt-2 space-y-3">
            {Object.entries(METRIC_GROUPS).map(([group, items]) => (
              <div key={group}>
                <p className="text-xs font-semibold uppercase text-slate-500">{group}</p>
                <div className="mt-1 flex flex-wrap gap-2">
                  {items.map((m) => (
                    <label key={m} className="flex items-center gap-1 text-sm">
                      <input
                        type="checkbox"
                        checked={metrics.includes(m)}
                        onChange={(e) =>
                          setMetrics((prev) =>
                            e.target.checked ? [...prev, m] : prev.filter((x) => x !== m)
                          )
                        }
                        aria-label={`Include metric ${m.replace(/_/g, " ")}`}
                      />
                      {m.replace(/_/g, " ")}
                    </label>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
        <section className="rounded-lg border p-4">
          <h3 className="font-medium">Step 2 — Group by</h3>
          <div className="mt-2 flex flex-wrap gap-4">
            <label className="flex items-center gap-1 text-sm">
              <input
                type="radio"
                name="groupBy"
                checked={groupBy === "summary"}
                onChange={() => setGroupBy("summary")}
                aria-label="Group by summary with no grouping"
              />
              Summary (no grouping)
            </label>
            {["agent", "queue", "channel", "date", "hour"].map((g) => (
              <label key={g} className="flex items-center gap-1 text-sm capitalize">
                <input
                  type="radio"
                  name="groupBy"
                  checked={groupBy === g}
                  onChange={() => setGroupBy(g)}
                  aria-label={`Group by ${g}`}
                />
                {g}
              </label>
            ))}
          </div>
        </section>
        <section className="rounded-lg border p-4">
          <h3 className="font-medium">Step 3 — Filters</h3>
          <p className="mt-1 text-sm text-slate-500">
            Uses global date range and filter chips from the top bar.
          </p>
        </section>
        <section className="rounded-lg border p-4">
          <h3 className="mb-2 font-medium">Step 4 — Preview</h3>
          {runError && <ErrorCard message={runError} onRetry={() => void runReport()} />}
          {(running || hasRun) && (
            <ReportChartCard
              chartConfig={chartConfig}
              loading={running}
              reportName={reportName || "report"}
            />
          )}
          <DataTable
            columns={Object.keys(preview[0] ?? { metric: "" }).map((k) => ({
              key: k,
              label: k.replace(/_/g, " "),
              sortable: true,
            }))}
            data={preview}
            pagination={false}
            loading={running && !hasRun}
          />
        </section>
        <div className="flex flex-wrap gap-2">
          <input
            type="text"
            placeholder="Report name"
            value={reportName}
            onChange={(e) => setReportName(e.target.value)}
            className="rounded border px-3 py-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500 dark:bg-slate-800"
            aria-label="Report name"
          />
          <button
            type="button"
            onClick={() => void runReport()}
            disabled={running}
            className="rounded bg-brand-600 px-4 py-2 text-sm text-white focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-50"
            aria-label="Run report preview"
          >
            {running ? "Running…" : "Run"}
          </button>
          <button
            type="button"
            onClick={() => void saveReport()}
            className="rounded border px-4 py-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500"
            aria-label="Save report"
          >
            Save Report
          </button>
          <button
            type="button"
            onClick={() => void exportReport("csv")}
            className="rounded border px-4 py-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500"
            aria-label="Export report as CSV"
          >
            Export CSV
          </button>
          <button
            type="button"
            onClick={() => void exportReport("xlsx")}
            className="rounded border px-4 py-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500"
            aria-label="Export report as XLSX"
          >
            Export XLSX
          </button>
          <button
            type="button"
            onClick={() => void exportReport("pdf")}
            className="rounded border px-4 py-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500"
            aria-label="Export report as PDF"
          >
            Export PDF
          </button>
        </div>
      </div>
    </div>
  );
}
