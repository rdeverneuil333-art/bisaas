"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Trash2 } from "lucide-react";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { ReportChartCard } from "@/components/reports/ReportChartCard";
import type {
  ChartConfig,
  MetricCatalogResponse,
  ReportConfig,
  ReportFilters,
  ReportSchedule,
  ReportTemplate,
} from "@/types/reports";
import { useUiStore } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";
import { Button } from "@/components/ui/Button";
import { SectionHeader } from "@/components/ui/SectionHeader";

const CHANNELS = ["voice", "chat", "email", "sms"];

const DEFAULT_SCHEDULE: ReportSchedule = {
  enabled: false,
  frequency: "weekly",
  time: "08:00",
  day_of_week: 1,
  day_of_month: 1,
  recipients: [],
  format: "csv",
};

type SavedReport = {
  report_id: string;
  name: string;
  description?: string;
  config?: ReportConfig;
  schedule?: ReportSchedule;
};

type FilterOption = { id: string; label: string };

function reportConfig(
  metrics: string[],
  groupBy: string,
  dateRange: { from: string; to: string },
  filters: ReportFilters,
  comparePrevious: boolean
): ReportConfig {
  const config: ReportConfig = {
    metrics,
    group_by: groupBy === "summary" ? null : groupBy,
    date_range: { date_from: dateRange.from, date_to: dateRange.to },
    filters: {
      agent_ids: filters.agent_ids?.length ? filters.agent_ids : undefined,
      queue_ids: filters.queue_ids?.length ? filters.queue_ids : undefined,
      channels: filters.channels?.length ? filters.channels : undefined,
      connector_ids: filters.connector_ids?.length ? filters.connector_ids : undefined,
      campaign_ids: filters.campaign_ids?.length ? filters.campaign_ids : undefined,
    },
  };
  if (comparePrevious) {
    config.compare_previous = true;
  }
  return config;
}

function toggleFilterValue(list: string[] | undefined, value: string, checked: boolean): string[] {
  const current = list ?? [];
  if (checked) {
    return current.includes(value) ? current : [...current, value];
  }
  return current.filter((item) => item !== value);
}

export default function ReportsPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const globalFilters = useUiStore((s) => s.selectedFilters);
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
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [comparePrevious, setComparePrevious] = useState(false);
  const [reportFilters, setReportFilters] = useState<ReportFilters>({});
  const [schedule, setSchedule] = useState<ReportSchedule>(DEFAULT_SCHEDULE);
  const [recipientInput, setRecipientInput] = useState("");
  const [metricSearch, setMetricSearch] = useState("");

  const { data: catalog } = useQuery({
    queryKey: ["metrics-catalog"],
    queryFn: async () => {
      const { data } = await apiClient.get<MetricCatalogResponse>("/metrics/catalog");
      return data;
    },
  });

  const { data: templates = [] } = useQuery({
    queryKey: ["report-templates"],
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: ReportTemplate[] }>("/reports/templates");
      return data.items ?? [];
    },
  });

  const { data: agents = [] } = useQuery({
    queryKey: ["report-filter-agents"],
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: { agent_id: string; name: string }[] }>("/agents");
      return (data.items ?? []).map((a) => ({ id: a.agent_id, label: a.name || a.agent_id }));
    },
  });

  const { data: queues = [] } = useQuery({
    queryKey: ["report-filter-queues"],
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: { queue_id: string; name: string }[] }>("/queues");
      return (data.items ?? []).map((q) => ({ id: q.queue_id, label: q.name || q.queue_id }));
    },
  });

  const { data: connectors = [] } = useQuery({
    queryKey: ["report-filter-connectors"],
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: { connector_id: string; display_name: string }[] }>(
        "/connectors"
      );
      return (data.items ?? []).map((c) => ({ id: c.connector_id, label: c.display_name || c.connector_id }));
    },
  });

  const { data: campaigns = [] } = useQuery({
    queryKey: ["report-filter-campaigns"],
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: { campaign_id: string; name: string }[] }>("/campaigns");
      return (data.items ?? []).map((c) => ({ id: c.campaign_id, label: c.name || c.campaign_id }));
    },
  });

  const { data: saved = [], isError, refetch } = useQuery({
    queryKey: ["saved-reports"],
    queryFn: async () => {
      const { data } = await apiClient.get("/reports");
      return (data.items ?? []) as SavedReport[];
    },
  });

  const metricLabelById = useMemo(() => {
    const map = new Map<string, string>();
    for (const category of catalog?.categories ?? []) {
      for (const metric of category.metrics) {
        map.set(metric.id, metric.label);
      }
    }
    return map;
  }, [catalog]);

  const filteredCategories = useMemo(() => {
    const query = metricSearch.trim().toLowerCase();
    if (!catalog) return [];
    if (!query) return catalog.categories;
    return catalog.categories
      .map((category) => ({
        ...category,
        metrics: category.metrics.filter(
          (metric) =>
            metric.id.toLowerCase().includes(query) || metric.label.toLowerCase().includes(query)
        ),
      }))
      .filter((category) => category.metrics.length > 0);
  }, [catalog, metricSearch]);

  useEffect(() => setPageTitle("Report Builder"), [setPageTitle]);

  useEffect(() => {
    setReportFilters({
      agent_ids: globalFilters.agentIds,
      queue_ids: globalFilters.queueIds,
      channels: globalFilters.channels,
      connector_ids: globalFilters.connectorIds,
    });
  }, [globalFilters]);

  const resetPreview = () => {
    setPreview([]);
    setChartConfig(null);
    setHasRun(false);
    setRunError(null);
  };

  const applyTemplate = (template: ReportTemplate) => {
    setSelectedReportId(null);
    setReportName(template.name);
    setMetrics(template.config.metrics ?? []);
    setGroupBy(template.config.group_by == null ? "summary" : (template.config.group_by ?? "agent"));
    resetPreview();
    toast.success(`Loaded template: ${template.name}`);
  };

  const loadReport = async (r: SavedReport) => {
    try {
      const { data } = await apiClient.get<SavedReport>(`/reports/${r.report_id}`);
      setSelectedReportId(data.report_id);
      setReportName(data.name);
      setMetrics(data.config?.metrics ?? []);
      setGroupBy(data.config?.group_by == null ? "summary" : (data.config?.group_by ?? "agent"));
      setReportFilters(data.config?.filters ?? {});
      setComparePrevious(Boolean(data.config?.compare_previous));
      setSchedule({ ...DEFAULT_SCHEDULE, ...(data.schedule ?? {}) });
      setRecipientInput((data.schedule?.recipients ?? []).join(", "));
      resetPreview();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not load report");
    }
  };

  const deleteReport = async (r: SavedReport) => {
    if (!confirm(`Delete ${r.name}? This cannot be undone.`)) return;
    setDeletingId(r.report_id);
    try {
      await apiClient.delete(`/reports/${r.report_id}`);
      if (selectedReportId === r.report_id) {
        setSelectedReportId(null);
        setReportName("");
        setMetrics([]);
        setGroupBy("agent");
        setReportFilters({});
        setComparePrevious(false);
        setSchedule(DEFAULT_SCHEDULE);
        resetPreview();
      }
      void qc.invalidateQueries({ queryKey: ["saved-reports"] });
      toast.success("Report deleted.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not delete report");
    } finally {
      setDeletingId(null);
    }
  };

  const buildPayload = () => {
    const recipients = recipientInput
      .split(",")
      .map((email) => email.trim())
      .filter(Boolean);
    return {
      name: reportName || "Untitled Report",
      config: reportConfig(metrics, groupBy, dateRange, reportFilters, comparePrevious),
      schedule: {
        ...schedule,
        recipients,
      },
    };
  };

  const ensureReportId = async (): Promise<string> => {
    const payload = buildPayload();
    if (selectedReportId) {
      await apiClient.put(`/reports/${selectedReportId}`, payload);
      return selectedReportId;
    }
    if (!reportName.trim()) {
      throw new Error("Enter a report name before saving or running.");
    }
    const { data } = await apiClient.post("/reports", payload);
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

  const renderFilterGroup = (
    title: string,
    options: FilterOption[],
    key: keyof ReportFilters,
    selected: string[] | undefined
  ) => (
    <div>
      <p className="text-xs font-semibold uppercase text-slate-500">{title}</p>
      <div className="mt-1 flex max-h-28 flex-wrap gap-2 overflow-y-auto">
        {options.length === 0 && <span className="text-xs text-slate-400">None available</span>}
        {options.map((option) => (
          <label key={option.id} className="flex items-center gap-1 text-sm">
            <input
              type="checkbox"
              checked={(selected ?? []).includes(option.id)}
              onChange={(e) =>
                setReportFilters((prev) => ({
                  ...prev,
                  [key]: toggleFilterValue(prev[key], option.id, e.target.checked),
                }))
              }
            />
            {option.label}
          </label>
        ))}
      </div>
    </div>
  );

  if (isError) {
    return (
      <div className="p-6">
        <ErrorCard message="Could not load saved reports." onRetry={() => void refetch()} />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6 lg:flex-row">
      <aside className="w-full shrink-0 space-y-4 lg:w-64">
        <div className="card card-padding">
          <h3 className="section-title text-base">Report Templates</h3>
          <ul className="max-h-56 space-y-2 overflow-y-auto text-sm">
            {templates.map((template) => (
              <li key={template.template_id}>
                <button
                  type="button"
                  onClick={() => applyTemplate(template)}
                  className="w-full rounded-xl px-3 py-2 text-left transition hover:bg-slate-50 dark:hover:bg-brand-800/40"
                >
                  <span className="block font-medium">{template.name}</span>
                  <span className="block text-xs text-slate-500">{template.description}</span>
                </button>
              </li>
            ))}
            {templates.length === 0 && <li className="text-slate-500">Loading templates…</li>}
          </ul>
        </div>
        <div className="card card-padding">
          <h3 className="section-title text-base">Saved Reports</h3>
          <ul className="space-y-1 text-sm">
            {saved.map((r) => (
              <li key={r.report_id} className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => void loadReport(r)}
                  className={`min-w-0 flex-1 rounded px-2 py-1 text-left hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-800 ${
                    selectedReportId === r.report_id ? "bg-brand-50 dark:bg-brand-900/30" : ""
                  }`}
                >
                  <span className="block truncate">{r.name}</span>
                </button>
                <button
                  type="button"
                  onClick={() => void deleteReport(r)}
                  disabled={deletingId === r.report_id}
                  className="rounded p-1 text-slate-400 hover:bg-critical/10 hover:text-critical disabled:opacity-50"
                  aria-label={`Delete report ${r.name}`}
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            ))}
            {saved.length === 0 && <li className="text-slate-500">No saved reports yet</li>}
          </ul>
        </div>
      </aside>

      <div className="min-w-0 flex-1 space-y-6">
        <section className="card card-padding">
          <SectionHeader
            title="Metrics"
            description={`${catalog?.total_count ?? 0} available · ${metrics.length} selected`}
          />
          <input
            type="search"
            value={metricSearch}
            onChange={(e) => setMetricSearch(e.target.value)}
            placeholder="Search metrics…"
            className="input-field mt-3"
          />
          <div className="mt-3 max-h-80 space-y-3 overflow-y-auto">
            {filteredCategories.map((category) => (
              <div key={category.name}>
                <p className="text-xs font-semibold uppercase text-slate-500">{category.name}</p>
                <div className="mt-1 flex flex-wrap gap-2">
                  {category.metrics.map((metric) => (
                    <label key={metric.id} className="flex items-center gap-1 text-sm" title={metric.description}>
                      <input
                        type="checkbox"
                        checked={metrics.includes(metric.id)}
                        onChange={(e) =>
                          setMetrics((prev) =>
                            e.target.checked ? [...prev, metric.id] : prev.filter((x) => x !== metric.id)
                          )
                        }
                      />
                      {metric.label}
                    </label>
                  ))}
                </div>
              </div>
            ))}
            {!catalog && <p className="text-sm text-slate-500">Loading metric catalog…</p>}
          </div>
        </section>

        <section className="card card-padding">
          <SectionHeader title="Group by" description="Choose how to break down your report data" />
          <div className="mt-2 flex flex-wrap gap-4">
            {(catalog?.group_by_options ?? [
              { id: "summary", label: "Summary (no grouping)" },
              { id: "agent", label: "Agent" },
              { id: "queue", label: "Queue" },
            ]).map((option) => (
              <label key={option.id} className="flex items-center gap-1 text-sm">
                <input
                  type="radio"
                  name="groupBy"
                  checked={groupBy === option.id}
                  onChange={() => setGroupBy(option.id)}
                />
                {option.label}
              </label>
            ))}
          </div>
          {groupBy === "summary" && (
            <label className="mt-3 flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={comparePrevious}
                onChange={(e) => setComparePrevious(e.target.checked)}
              />
              Compare to previous period (adds _previous and _change_pct columns)
            </label>
          )}
        </section>

        <section className="card card-padding">
          <SectionHeader
            title="Filters"
            description="Report-specific filters (initialized from top-bar). Date range uses the global picker."
          />
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            {renderFilterGroup("Agents", agents, "agent_ids", reportFilters.agent_ids)}
            {renderFilterGroup("Queues", queues, "queue_ids", reportFilters.queue_ids)}
            {renderFilterGroup(
              "Channels",
              CHANNELS.map((c) => ({ id: c, label: c })),
              "channels",
              reportFilters.channels
            )}
            {renderFilterGroup("Connectors", connectors, "connector_ids", reportFilters.connector_ids)}
            {renderFilterGroup("Campaigns", campaigns, "campaign_ids", reportFilters.campaign_ids)}
          </div>
        </section>

        <section className="card card-padding">
          <SectionHeader title="Schedule" description="Optional automated email delivery" />
          <div className="mt-2 grid gap-3 md:grid-cols-2">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={Boolean(schedule.enabled)}
                onChange={(e) => setSchedule((prev) => ({ ...prev, enabled: e.target.checked }))}
              />
              Enable scheduled email delivery
            </label>
            <label className="text-sm">
              Frequency
              <select
                value={schedule.frequency ?? "weekly"}
                onChange={(e) =>
                  setSchedule((prev) => ({
                    ...prev,
                    frequency: e.target.value as ReportSchedule["frequency"],
                  }))
                }
                className="input-field mt-1.5"
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </label>
            <label className="text-sm">
              Time (HH:MM, tenant timezone)
              <input
                type="time"
                value={schedule.time ?? "08:00"}
                onChange={(e) => setSchedule((prev) => ({ ...prev, time: e.target.value }))}
                className="input-field mt-1.5"
              />
            </label>
            {schedule.frequency === "weekly" && (
              <label className="text-sm">
                Day of week (0=Mon)
                <input
                  type="number"
                  min={0}
                  max={6}
                  value={schedule.day_of_week ?? 1}
                  onChange={(e) =>
                    setSchedule((prev) => ({ ...prev, day_of_week: Number(e.target.value) }))
                  }
                  className="input-field mt-1.5"
                />
              </label>
            )}
            {schedule.frequency === "monthly" && (
              <label className="text-sm">
                Day of month
                <input
                  type="number"
                  min={1}
                  max={28}
                  value={schedule.day_of_month ?? 1}
                  onChange={(e) =>
                    setSchedule((prev) => ({ ...prev, day_of_month: Number(e.target.value) }))
                  }
                  className="input-field mt-1.5"
                />
              </label>
            )}
            <label className="text-sm md:col-span-2">
              Recipients (comma-separated emails)
              <input
                type="text"
                value={recipientInput}
                onChange={(e) => setRecipientInput(e.target.value)}
                placeholder="ops@company.com, manager@company.com"
                className="input-field mt-1.5"
              />
            </label>
            <label className="text-sm">
              Export format
              <select
                value={schedule.format ?? "csv"}
                onChange={(e) =>
                  setSchedule((prev) => ({
                    ...prev,
                    format: e.target.value as ReportSchedule["format"],
                  }))
                }
                className="input-field mt-1.5"
              >
                <option value="csv">CSV</option>
                <option value="xlsx">XLSX</option>
                <option value="pdf">PDF</option>
              </select>
            </label>
          </div>
        </section>

        <section className="card card-padding">
          <SectionHeader title="Preview" description="Run the report to see chart and table output" />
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
              label: metricLabelById.get(k) ?? k.replace(/_/g, " "),
              sortable: true,
            }))}
            data={preview}
            pagination={false}
            loading={running && !hasRun}
          />
        </section>

        <div className="card card-padding flex flex-wrap items-center gap-3">
          <input
            type="text"
            placeholder="Report name"
            value={reportName}
            onChange={(e) => setReportName(e.target.value)}
            className="input-field max-w-xs"
          />
          <Button onClick={() => void runReport()} disabled={running}>
            {running ? "Running…" : "Run Report"}
          </Button>
          <Button variant="secondary" onClick={() => void saveReport()}>
            Save
          </Button>
          <Button variant="secondary" onClick={() => void exportReport("csv")}>
            CSV
          </Button>
          <Button variant="secondary" onClick={() => void exportReport("xlsx")}>
            XLSX
          </Button>
          <Button variant="secondary" onClick={() => void exportReport("pdf")}>
            PDF
          </Button>
        </div>
      </div>
    </div>
  );
}
