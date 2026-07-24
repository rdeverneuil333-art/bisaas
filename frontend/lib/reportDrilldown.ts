import type { MetricCatalogMaps } from "@/lib/reportUtils";
import { resolveMetricId } from "@/lib/reportUtils";
import type { ReportConfig } from "@/types/reports";

const BLOCKED_GROUP_BY = new Set(["disposition", "campaign"]);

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

const NON_DRILLABLE_METRICS = new Set([
  "agent_occupancy",
  "nps_score",
  "handle_time_distribution",
  "csat_distribution",
  "channel_distribution",
  "disposition_distribution",
  "top_dispositions",
  "disposition_by_agent",
  "disposition_by_queue",
  "repeat_contact_by_queue",
  "repeat_contact_by_channel",
  "agent_ranking",
  "volume_trend",
  "aht_trend",
  "abandon_rate_trend",
  "sla_trend",
  "csat_trend",
  "fcr_trend",
  "repeat_contact_rate_trend",
  "volume_heatmap",
  "aht_heatmap",
  "abandon_heatmap",
  "service_level",
  "sla_compliance",
  "avg_interactions_per_agent",
  "list_penetration",
  "conversion_rate",
]);

const NON_DRILLABLE_UNITS = new Set(["distribution", "trend", "heatmap", "list"]);

const ENGINE_ONLY_DRILLABLE = new Set([
  "short_abandoned_count",
  "true_abandoned_count",
  "true_abandon_rate",
  "max_abandon_wait",
]);

export type DrillDownInteraction = {
  interaction_id: string;
  started_at: string | null;
  agent_name: string | null;
  agent_id: string | null;
  queue_name: string | null;
  queue_id: string | null;
  direction: string | null;
  channel: string | null;
  duration_seconds: number | null;
  talk_time_seconds: number | null;
  queue_time_seconds: number | null;
  wrap_time_seconds: number | null;
  disposition_name: string | null;
  abandoned: boolean | null;
  answered_at: string | null;
  ended_at: string | null;
  csat_score: number | null;
  nps_score: number | null;
  fcr: boolean | null;
  team_name: string | null;
};

export type DrillDownResponse = {
  metric: string;
  metric_label: string;
  context_label: string;
  items: DrillDownInteraction[];
  next_cursor: string | null;
  has_more: boolean;
};

export function isHeatmapRow(row: Record<string, unknown>): boolean {
  return "day" in row && "hour" in row && "metric" in row;
}

export function extractDrillDownRowContext(
  row: Record<string, unknown>,
  groupBy: string | null | undefined
): Record<string, unknown> {
  const context: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(row)) {
    if (DIMENSION_COLUMNS.has(key)) {
      context[key] = value;
    }
  }
  if (groupBy && groupBy !== "summary" && !BLOCKED_GROUP_BY.has(groupBy)) {
    // Row context is dimension-only; metric columns are passed separately.
  }
  return context;
}

export function isMetricColumnDrillable(
  columnKey: string,
  row: Record<string, unknown>,
  reportConfig: ReportConfig,
  metricMaps: MetricCatalogMaps
): boolean {
  const groupBy = reportConfig.group_by;
  if (groupBy && BLOCKED_GROUP_BY.has(groupBy)) {
    return false;
  }
  if (DIMENSION_COLUMNS.has(columnKey) || columnKey === "value") {
    return false;
  }
  if (columnKey.endsWith("_previous") || columnKey.endsWith("_change_pct")) {
    return false;
  }
  if (isHeatmapRow(row)) {
    return false;
  }

  const metricId = resolveMetricId(columnKey, metricMaps);
  if (!metricId) {
    return false;
  }
  if (NON_DRILLABLE_METRICS.has(metricId)) {
    return false;
  }
  if (metricMaps.distributionById.get(metricId)) {
    return false;
  }
  if (metricMaps.engineOnlyById.get(metricId) && !ENGINE_ONLY_DRILLABLE.has(metricId)) {
    return false;
  }

  const unit = metricMaps.unitById.get(metricId) ?? "count";
  if (NON_DRILLABLE_UNITS.has(unit)) {
    return false;
  }

  return true;
}
