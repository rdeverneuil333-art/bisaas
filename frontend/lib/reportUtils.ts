import { apiClient } from "@/services/apiClient";
import { UNIT_LABELS } from "@/lib/metricPresets";

const DIMENSION_COLUMNS = new Set([
  "agent_id",
  "agent_name",
  "queue_id",
  "queue_name",
  "campaign_id",
  "campaign_name",
  "channel",
  "team_id",
  "team_name",
  "disposition_name",
  "date",
  "week",
  "month",
  "hour",
  "bucket",
  "series",
  "day",
  "metric",
]);

const DIMENSION_LABELS: Record<string, string> = {
  agent_id: "Agent ID",
  agent_name: "Agent",
  queue_id: "Queue ID",
  queue_name: "Queue",
  campaign_id: "Campaign ID",
  campaign_name: "Campaign",
  channel: "Channel",
  team_id: "Team ID",
  team_name: "Team",
  disposition_name: "Disposition",
  date: "Date",
  week: "Week",
  month: "Month",
  hour: "Hour",
  bucket: "Bucket",
  series: "Series",
  day: "Day",
  metric: "Metric",
  value: "Value",
};

const REPORT_UNIT_SUFFIX: Record<string, string> = {
  count: "count",
  percent: "%",
  seconds: "seconds",
  score: "score",
};

export type MetricCatalogMaps = {
  labelById: Map<string, string>;
  unitById: Map<string, string>;
  idByLabel: Map<string, string>;
  engineOnlyById: Map<string, boolean>;
  distributionById: Map<string, boolean>;
};

export function metricMapsFromCatalog(
  categories:
    | {
        metrics: {
          id: string;
          label: string;
          unit?: string;
          engine_only?: boolean;
          distribution?: boolean;
        }[];
      }[]
    | undefined
): MetricCatalogMaps {
  const labelById = new Map<string, string>();
  const unitById = new Map<string, string>();
  const idByLabel = new Map<string, string>();
  const engineOnlyById = new Map<string, boolean>();
  const distributionById = new Map<string, boolean>();
  for (const category of categories ?? []) {
    for (const metric of category.metrics) {
      labelById.set(metric.id, metric.label);
      unitById.set(metric.id, metric.unit ?? "count");
      idByLabel.set(metric.label, metric.id);
      engineOnlyById.set(metric.id, Boolean(metric.engine_only));
      distributionById.set(metric.id, Boolean(metric.distribution));
    }
  }
  return { labelById, unitById, idByLabel, engineOnlyById, distributionById };
}

/** @deprecated Use metricMapsFromCatalog().labelById */
export function metricLabelMapFromCatalog(
  categories: { metrics: { id: string; label: string }[] }[] | undefined
): Map<string, string> {
  return metricMapsFromCatalog(categories).labelById;
}

function metricHeaderLabel(metricId: string, maps: MetricCatalogMaps): string {
  const label = maps.labelById.get(metricId) ?? metricId.replace(/_/g, " ");
  const unit = maps.unitById.get(metricId) ?? "count";
  const suffix = REPORT_UNIT_SUFFIX[unit];
  if (!suffix || unit === "trend" || unit === "distribution" || unit === "heatmap" || unit === "list") {
    return label;
  }
  return `${label} (${suffix})`;
}

export function resolveMetricId(columnKey: string, maps: MetricCatalogMaps): string | undefined {
  if (maps.labelById.has(columnKey)) return columnKey;
  if (columnKey.endsWith("_previous")) {
    const base = columnKey.slice(0, -"_previous".length);
    return maps.labelById.has(base) ? base : undefined;
  }
  if (columnKey.endsWith("_change_pct")) {
    const base = columnKey.slice(0, -"_change_pct".length);
    return maps.labelById.has(base) ? base : undefined;
  }
  return maps.idByLabel.get(columnKey);
}

export function reportColumnHeader(
  columnKey: string,
  maps: MetricCatalogMaps,
  reportMetricIds: string[] = []
): string {
  if (DIMENSION_COLUMNS.has(columnKey)) {
    return DIMENSION_LABELS[columnKey] ?? columnKey.replace(/_/g, " ");
  }

  if (columnKey.endsWith("_previous")) {
    const metricId = resolveMetricId(columnKey, maps);
    if (metricId) return `${metricHeaderLabel(metricId, maps)} (Previous)`;
  }

  if (columnKey.endsWith("_change_pct")) {
    const metricId = resolveMetricId(columnKey, maps);
    if (metricId) {
      const label = maps.labelById.get(metricId) ?? metricId.replace(/_/g, " ");
      return `${label} Change (%)`;
    }
  }

  const metricId = resolveMetricId(columnKey, maps);
  if (metricId) return metricHeaderLabel(metricId, maps);

  if (columnKey === "value" && reportMetricIds.length === 1) {
    return metricHeaderLabel(reportMetricIds[0], maps);
  }

  return DIMENSION_LABELS[columnKey] ?? columnKey.replace(/_/g, " ");
}

export function formatReportNumber(value: unknown): unknown {
  if (value == null || value === "") return value;
  if (typeof value === "number" && Number.isFinite(value)) {
    return Math.round(value * 100) / 100;
  }
  if (typeof value === "string") {
    const trimmed = value.trim();
    if (trimmed === "") return value;
    const parsed = Number(trimmed);
    if (!Number.isNaN(parsed)) return Math.round(parsed * 100) / 100;
  }
  return value;
}

export function formatReportDisplayValue(value: unknown): string {
  const formatted = formatReportNumber(value);
  if (formatted == null || formatted === "") return "—";
  if (typeof formatted === "number") {
    return formatted.toFixed(2);
  }
  return String(formatted);
}

export function formatReportRows(rows: Record<string, unknown>[]): Record<string, unknown>[] {
  return rows.map((row) => {
    const next: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(row)) {
      next[key] = formatReportNumber(value);
    }
    return next;
  });
}

export function buildReportTableColumns(
  rows: Record<string, unknown>[],
  maps: MetricCatalogMaps,
  reportMetricIds: string[] = []
) {
  return Object.keys(rows[0] ?? { metric: "" }).map((key) => ({
    key,
    label: reportColumnHeader(key, maps, reportMetricIds),
    sortable: true,
    render: (row: Record<string, unknown>) => formatReportDisplayValue(row[key]),
  }));
}

export function unitLabelForMetric(metricId: string, maps: MetricCatalogMaps): string {
  const unit = maps.unitById.get(metricId) ?? "count";
  return UNIT_LABELS[unit] ?? REPORT_UNIT_SUFFIX[unit] ?? unit;
}

export async function downloadReportExport(
  reportId: string,
  reportName: string,
  format: "csv" | "xlsx" | "pdf"
): Promise<void> {
  const res = await apiClient.get(`/reports/${reportId}/export`, {
    params: { format },
    responseType: "blob",
  });
  const blob = res.data as Blob;
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${reportName || "report"}.${format}`;
  anchor.click();
  URL.revokeObjectURL(url);
}

export function canExportReports(role: string | undefined): boolean {
  return role === "admin" || role === "supervisor" || role === "analyst";
}
