"use client";

import { useEffect, useMemo, useState } from "react";
import { ServiceLevelMethodSelect } from "@/components/metrics/ServiceLevelMethodSelect";
import { isServiceLevelMethod, type ServiceLevelMethod } from "@/lib/serviceLevel";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Trash2, ExternalLink } from "lucide-react";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { ReportResultsPanel } from "@/components/reports/ReportResultsPanel";
import type {
  ChartConfig,
  MetricCatalogResponse,
  ReportConfig,
  ReportDisplayMode,
  ReportFilters,
  ReportSchedule,
  ReportTemplate,
  TrendInterval,
} from "@/types/reports";
import { useUiStore } from "@/stores/uiStore";
import type { DateRange } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";
import { Button } from "@/components/ui/Button";
import { CollapsibleSection } from "@/components/ui/CollapsibleSection";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { EmptyState } from "@/components/ui/EmptyState";
import { Skeleton } from "@/components/ui/Skeleton";
import { ConfigVersionHistory } from "@/components/config/ConfigVersionHistory";
import { DateRangeSelector } from "@/components/layout/DateRangeSelector";
import { MetricPickerPanel } from "@/components/metrics/MetricPickerPanel";
import { dateRangeFromReportConfig, formatDateRangeLabel } from "@/lib/dateRangeUtils";
import {
  downloadReportExport,
  metricMapsFromCatalog,
} from "@/lib/reportUtils";
import {
  filterCompatibleGroupByOptions,
  hasIntervalMetrics,
  hasTrendMetrics,
  validateReportSelection,
} from "@/lib/metricCompatibility";
import {
  CheckboxListActions,
  countSelected,
  mergeSelections,
  removeSelections,
} from "@/components/ui/CheckboxListActions";
import { isAxiosError } from "axios";

const CHANNELS = ["voice", "chat", "email", "sms"];

const DISPLAY_MODE_OPTIONS: { id: ReportDisplayMode; label: string; description: string }[] = [
  { id: "table", label: "Table", description: "Show tabular data only" },
  { id: "chart", label: "Chart", description: "Show chart visualization only" },
  { id: "both", label: "Both", description: "Show chart and table together" },
];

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

const SL_METRIC_IDS = new Set(["service_level", "sla_compliance", "sla_trend"]);

function reportConfig(
  metrics: string[],
  groupBy: string,
  dateRange: { from: string; to: string },
  filters: ReportFilters,
  comparePrevious: boolean,
  trendInterval: TrendInterval,
  displayMode: ReportDisplayMode,
  serviceLevelMethod: ServiceLevelMethod | null = null
): ReportConfig {
  const config: ReportConfig = {
    metrics,
    group_by: groupBy === "summary" ? null : groupBy,
    date_range: { date_from: dateRange.from, date_to: dateRange.to },
    display_mode: displayMode,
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
  if (trendInterval) {
    config.trend_interval = trendInterval;
  }
  if (serviceLevelMethod && metrics.some((m) => SL_METRIC_IDS.has(m))) {
    config.service_level_method = serviceLevelMethod;
  }
  return config;
}

function formatReportError(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (detail && typeof detail === "object" && "issues" in detail) {
      const issues = (detail as { issues?: { explanation?: string }[] }).issues ?? [];
      if (issues.length > 0) {
        return issues.map((issue) => issue.explanation).filter(Boolean).join(" ");
      }
      if ("message" in detail && typeof detail.message === "string") {
        return detail.message;
      }
    }
    if (typeof detail === "string") {
      return detail;
    }
  }
  return error instanceof Error ? error.message : "Request failed";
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
  const globalDateRange = useUiStore((s) => s.dateRange);
  const globalFilters = useUiStore((s) => s.selectedFilters);
  const qc = useQueryClient();

  const [metrics, setMetrics] = useState<string[]>([]);
  const [groupBy, setGroupBy] = useState("agent");
  const [reportDateRange, setReportDateRange] = useState<DateRange>(() => globalDateRange);
  const [trendInterval, setTrendInterval] = useState<TrendInterval>("hour");
  const [slMethod, setSlMethod] = useState<ServiceLevelMethod | null>(null);
  const [reportName, setReportName] = useState("");
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);
  const [preview, setPreview] = useState<Record<string, unknown>[]>([]);
  const [chartConfig, setChartConfig] = useState<ChartConfig | null>(null);
  const [hasRun, setHasRun] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [reportToDelete, setReportToDelete] = useState<SavedReport | null>(null);
  const [comparePrevious, setComparePrevious] = useState(false);
  const [displayMode, setDisplayMode] = useState<ReportDisplayMode>("both");
  const [reportFilters, setReportFilters] = useState<ReportFilters>({});
  const [schedule, setSchedule] = useState<ReportSchedule>(DEFAULT_SCHEDULE);
  const [recipientInput, setRecipientInput] = useState("");

  const { data: catalog } = useQuery({
    queryKey: ["metrics-catalog"],
    queryFn: async () => {
      const { data } = await apiClient.get<MetricCatalogResponse>("/metrics/catalog");
      return data;
    },
  });

  const { data: templates = [], isLoading: templatesLoading } = useQuery({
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

  const metricMaps = useMemo(
    () => metricMapsFromCatalog(catalog?.categories),
    [catalog]
  );

  const compatibilityIssues = useMemo(
    () => (metrics.length === 0 ? [] : validateReportSelection(metrics, groupBy, catalog)),
    [metrics, groupBy, catalog]
  );

  const allowedGroupBys = useMemo(
    () => filterCompatibleGroupByOptions(metrics, catalog),
    [metrics, catalog]
  );

  const hasCompatibilityErrors = compatibilityIssues.length > 0;

  const showIntervalControl = useMemo(
    () => hasIntervalMetrics(metrics, catalog) && groupBy === "summary",
    [metrics, catalog, groupBy]
  );

  const intervalOptions = catalog?.trend_interval_options ?? [
    { id: "30min" as const, label: "30 minutes" },
    { id: "hour" as const, label: "Hour" },
    { id: "day" as const, label: "Day" },
    { id: "week" as const, label: "Week" },
  ];

  useEffect(() => {
    if (!allowedGroupBys || metrics.length === 0) return;
    if (!allowedGroupBys.has(groupBy)) {
      const fallback = allowedGroupBys.has("summary")
        ? "summary"
        : [...allowedGroupBys][0] ?? "summary";
      setGroupBy(fallback);
    }
  }, [allowedGroupBys, groupBy, metrics.length]);

  useEffect(() => {
    if (hasIntervalMetrics(metrics, catalog) && comparePrevious) {
      setComparePrevious(false);
    }
  }, [metrics, catalog, comparePrevious]);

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
    setTrendInterval(template.config.trend_interval ?? "hour");
    setDisplayMode(template.config.display_mode ?? "both");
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
      setTrendInterval(data.config?.trend_interval ?? "hour");
      setDisplayMode(data.config?.display_mode ?? "both");
      setSlMethod(isServiceLevelMethod(data.config?.service_level_method) ? data.config.service_level_method : null);
      if (data.config?.date_range?.date_from && data.config?.date_range?.date_to) {
        setReportDateRange(
          dateRangeFromReportConfig(data.config.date_range.date_from, data.config.date_range.date_to)
        );
      }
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
    setDeletingId(r.report_id);
    try {
      await apiClient.delete(`/reports/${r.report_id}`);
      if (selectedReportId === r.report_id) {
        setSelectedReportId(null);
        setReportName("");
        setMetrics([]);
        setGroupBy("agent");
        setTrendInterval("hour");
        setDisplayMode("both");
        setSlMethod(null);
        setReportDateRange(globalDateRange);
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
      setReportToDelete(null);
    }
  };

  const buildPayload = () => {
    const recipients = recipientInput
      .split(",")
      .map((email) => email.trim())
      .filter(Boolean);
    return {
      name: reportName || "Untitled Report",
      config: reportConfig(
        metrics,
        groupBy,
        { from: reportDateRange.from, to: reportDateRange.to },
        reportFilters,
        comparePrevious,
        trendInterval,
        displayMode,
        slMethod
      ),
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
    if (hasCompatibilityErrors) {
      toast.error("Resolve incompatible metric selections before running the report.");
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
      setRunError(formatReportError(e));
      setPreview([]);
      setChartConfig(null);
      setHasRun(false);
    } finally {
      setRunning(false);
    }
  };

  const saveReport = async () => {
    if (hasCompatibilityErrors) {
      toast.error("Resolve incompatible metric selections before saving.");
      return;
    }
    try {
      await ensureReportId();
      toast.success("Report saved.");
      void qc.invalidateQueries({ queryKey: ["saved-reports"] });
    } catch (e) {
      toast.error(formatReportError(e));
    }
  };

  const exportReport = async (format: "csv" | "xlsx" | "pdf") => {
    try {
      const id = await ensureReportId();
      await downloadReportExport(id, reportName || "report", format);
      toast.success(`Exported as ${format.toUpperCase()}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Export failed");
    }
  };

  const openReportInTab = async () => {
    try {
      const id = selectedReportId ?? (await ensureReportId());
      window.open(`/reports/${id}`, "_blank", "noopener,noreferrer");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not open report view");
    }
  };

  const renderFilterGroup = (
    title: string,
    options: FilterOption[],
    key: keyof ReportFilters,
    selected: string[] | undefined
  ) => {
    const optionIds = options.map((option) => option.id);
    const selectedIds = selected ?? [];

    return (
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-semibold uppercase text-slate-500">{title}</p>
          <CheckboxListActions
            totalCount={options.length}
            selectedCount={countSelected(selectedIds, optionIds)}
            onSelectAll={() =>
              setReportFilters((prev) => ({
                ...prev,
                [key]: mergeSelections(selectedIds, optionIds),
              }))
            }
            onUnselectAll={() =>
              setReportFilters((prev) => ({
                ...prev,
                [key]: removeSelections(selectedIds, optionIds),
              }))
            }
          />
        </div>
        <div className="mt-1 flex max-h-28 flex-wrap gap-2 overflow-y-auto">
          {options.length === 0 && <span className="text-xs text-slate-400">None available</span>}
          {options.map((option) => (
            <label key={option.id} className="choice-field">
              <input
                type="checkbox"
                checked={selectedIds.includes(option.id)}
                className="checkbox-field"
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
      <ConfirmDialog
        open={reportToDelete !== null}
        title="Delete report"
        description={
          reportToDelete
            ? `Delete "${reportToDelete.name}"? This cannot be undone.`
            : "This cannot be undone."
        }
        confirmLabel="Delete"
        loading={deletingId !== null}
        onConfirm={() => reportToDelete && void deleteReport(reportToDelete)}
        onCancel={() => setReportToDelete(null)}
      />
      <aside className="w-full shrink-0 space-y-4 lg:w-64">
        <CollapsibleSection id="templates" title="Report Templates" defaultExpanded>
          <ul className="max-h-56 space-y-2 overflow-y-auto text-sm">
            {templatesLoading
              ? Array.from({ length: 4 }).map((_, index) => (
                  <li key={index} aria-busy="true">
                    <Skeleton className="h-14 w-full rounded-xl" />
                  </li>
                ))
              : templates.length === 0
                ? (
                    <li className="text-slate-500">No templates available</li>
                  )
                : templates.map((template) => (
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
          </ul>
        </CollapsibleSection>
        <CollapsibleSection id="saved-reports" title="Saved Reports" defaultExpanded>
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
                  onClick={() => window.open(`/reports/${r.report_id}`, "_blank", "noopener,noreferrer")}
                  className="rounded p-1 text-slate-400 hover:bg-brand-50 hover:text-brand-600 dark:hover:bg-brand-900/40 dark:hover:text-accent"
                  aria-label={`Open ${r.name} in new tab`}
                  title="View in new tab"
                >
                  <ExternalLink className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setReportToDelete(r)}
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
        </CollapsibleSection>
        {selectedReportId && (
          <ConfigVersionHistory
            resourceType="reports"
            resourceId={selectedReportId}
            onRestored={() => {
              const current = saved.find((r) => r.report_id === selectedReportId);
              if (current) void loadReport(current);
            }}
          />
        )}
      </aside>

      <div className="min-w-0 flex-1 space-y-6">
        <div className="sticky top-0 z-10 -mx-1 flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200/80 bg-white/90 px-4 py-3 shadow-sm backdrop-blur-xl dark:border-slate-700 dark:bg-brand-950/90">
          <input
            type="text"
            placeholder="Report name"
            value={reportName}
            onChange={(e) => setReportName(e.target.value)}
            className="input-field min-w-[180px] max-w-xs flex-1"
            aria-label="Report name"
          />
          <Button onClick={() => void runReport()} disabled={running || hasCompatibilityErrors}>
            {running ? "Running…" : "Run Report"}
          </Button>
          <Button variant="secondary" onClick={() => void saveReport()} disabled={hasCompatibilityErrors}>
            Save
          </Button>
          <Button
            variant="secondary"
            onClick={() => void openReportInTab()}
            disabled={running || hasCompatibilityErrors}
            className="gap-1.5"
          >
            <ExternalLink className="h-4 w-4" />
            View in tab
          </Button>
        </div>

        <CollapsibleSection
          id="metrics"
          title="Report metrics"
          description="Metrics are filtered to prevent incompatible combinations (interval vs aggregate, queue vs agent, FCR vs operational, inbound vs outbound, voice vs digital)."
          defaultExpanded
        >
          <MetricPickerPanel
            catalog={catalog}
            selected={metrics}
            onChange={setMetrics}
            mode="report"
            groupBy={groupBy}
            hideHeader
            description={`${catalog?.total_count ?? 0} contact-centre metrics available · ${metrics.length} selected`}
          />
        </CollapsibleSection>

        <CollapsibleSection
          id="date-range"
          title="Date range"
          description="Historical period for this report. Independent from the top-bar date picker on other pages."
          defaultExpanded
        >
          <div className="flex flex-col gap-3">
            <DateRangeSelector value={reportDateRange} onChange={setReportDateRange} />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-slate-600 dark:text-slate-300">
                Selected:{" "}
                <span className="font-medium text-slate-900 dark:text-white">
                  {formatDateRangeLabel(reportDateRange.from, reportDateRange.to)}
                </span>
              </p>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => setReportDateRange(globalDateRange)}
              >
                Use top-bar range
              </Button>
            </div>
          </div>
        </CollapsibleSection>

        <CollapsibleSection
          id="group-by"
          title="Group by"
          description="Choose how to break down your report data"
          defaultExpanded
        >
          <div className="flex flex-wrap gap-4">
            {(catalog?.group_by_options ?? [
              { id: "summary", label: "Summary (no grouping)" },
              { id: "agent", label: "Agent" },
              { id: "queue", label: "Queue" },
              { id: "team", label: "Team" },
              { id: "disposition", label: "Disposition" },
            ]).map((option) => {
              const disabled =
                metrics.length > 0 &&
                allowedGroupBys !== null &&
                !allowedGroupBys.has(option.id);
              return (
                <label
                  key={option.id}
                  title={
                    disabled
                      ? "This grouping is incompatible with the selected metrics."
                      : undefined
                  }
                  className={`flex items-center gap-1 text-sm ${disabled ? "cursor-not-allowed opacity-50" : ""}`}
                >
                  <input
                    type="radio"
                    name="groupBy"
                    checked={groupBy === option.id}
                    disabled={disabled}
                    onChange={() => setGroupBy(option.id)}
                  />
                  {option.label}
                </label>
              );
            })}
          </div>
          {groupBy === "summary" && (
            <label className="mt-3 flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={comparePrevious}
                disabled={hasIntervalMetrics(metrics, catalog)}
                onChange={(e) => setComparePrevious(e.target.checked)}
              />
              Compare to previous period (adds _previous and _change_pct columns)
            </label>
          )}
        </CollapsibleSection>

        {metrics.some((m) => SL_METRIC_IDS.has(m)) && (
          <CollapsibleSection
            id="service-level-method"
            title="Service Level calculation"
            description="How Service Level is calculated in this report. Saved with the report."
            defaultExpanded
          >
            <ServiceLevelMethodSelect id="report-sl-method" value={slMethod} onChange={setSlMethod} compact />
          </CollapsibleSection>
        )}

        {showIntervalControl && (
          <CollapsibleSection
            id="interval"
            title="Interval"
            description={
              hasTrendMetrics(metrics, catalog)
                ? "Bucket size for trend metrics across the selected date range"
                : "Heatmap metrics use day-of-week and hour-of-day cells"
            }
            defaultExpanded
          >
            {hasTrendMetrics(metrics, catalog) ? (
              <div className="flex flex-wrap gap-4">
                {intervalOptions.map((option) => (
                  <label key={option.id} className="flex items-center gap-1 text-sm">
                    <input
                      type="radio"
                      name="trendInterval"
                      checked={trendInterval === option.id}
                      onChange={() => setTrendInterval(option.id)}
                    />
                    {option.label}
                  </label>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-500">
                Heatmap metrics are always shown by day of week and hour of day.
              </p>
            )}
          </CollapsibleSection>
        )}

        <CollapsibleSection
          id="filters"
          title="Filters"
          description="Report-specific filters (initialized from top-bar on load)."
          defaultExpanded={false}
        >
          <div className="grid gap-4 md:grid-cols-2">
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
        </CollapsibleSection>

        <CollapsibleSection
          id="display"
          title="Display output"
          description="Choose how report results are shown in the preview"
          defaultExpanded
        >
          <div className="grid gap-3 sm:grid-cols-3">
            {DISPLAY_MODE_OPTIONS.map((option) => (
              <label
                key={option.id}
                className={`flex cursor-pointer flex-col rounded-xl border p-3 transition ${
                  displayMode === option.id
                    ? "border-brand-500 bg-brand-50 dark:border-brand-600 dark:bg-brand-950/40"
                    : "border-slate-200 hover:border-slate-300 dark:border-slate-700 dark:hover:border-slate-600"
                }`}
              >
                <span className="flex items-center gap-2 text-sm font-medium">
                  <input
                    type="radio"
                    name="displayMode"
                    checked={displayMode === option.id}
                    onChange={() => setDisplayMode(option.id)}
                  />
                  {option.label}
                </span>
                <span className="mt-1 pl-6 text-xs text-slate-500">{option.description}</span>
              </label>
            ))}
          </div>
        </CollapsibleSection>

        <CollapsibleSection
          id="schedule"
          title="Schedule"
          description="Optional automated email delivery"
          defaultExpanded={false}
        >
          <div className="grid gap-3 md:grid-cols-2">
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
        </CollapsibleSection>

        <CollapsibleSection
          id="preview"
          title="Preview"
          description={`Run the report to see chart and table output for ${formatDateRangeLabel(reportDateRange.from, reportDateRange.to)}`}
          defaultExpanded
        >
          {runError && <ErrorCard message={runError} onRetry={() => void runReport()} />}
          {(running || hasRun) && (
            <ReportResultsPanel
              rows={preview}
              chartConfig={chartConfig}
              displayMode={displayMode}
              metricMaps={metricMaps}
              reportMetricIds={metrics}
              loading={running}
              reportName={reportName || "report"}
              preview
            />
          )}
          {!hasRun && !running && !runError && (
            <EmptyState
              title="No preview yet"
              description="Configure metrics and filters, then run the report to see results here."
              action={
                <Button onClick={() => void runReport()} disabled={running || hasCompatibilityErrors}>
                  Run Report
                </Button>
              }
            />
          )}
        </CollapsibleSection>

        <CollapsibleSection id="actions" title="Export" defaultExpanded>
          <div className="flex flex-wrap items-center gap-3">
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
        </CollapsibleSection>
      </div>
    </div>
  );
}
