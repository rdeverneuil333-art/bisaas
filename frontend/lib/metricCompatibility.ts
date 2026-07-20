import type { MetricCatalogEntry, MetricCatalogResponse } from "@/types/reports";

export type ReportCompatibilityIssue = {
  code: string;
  explanation: string;
  metric_a?: string;
  metric_b?: string;
  label_a?: string;
  label_b?: string;
  group_by?: string;
  family_a?: string;
  family_b?: string;
  label_family_a?: string;
  label_family_b?: string;
};

const INTERVAL = "interval";
const PERIOD_AGGREGATE = "period_aggregate";
const QUEUE_LEVEL = "queue_level";
const AGENT_LEVEL = "agent_level";
const FCR_LOOKBACK = "fcr_lookback";
const OPERATIONAL = "operational";
const INBOUND = "inbound";
const OUTBOUND = "outbound";
const VOICE = "voice";
const DIGITAL = "digital";

const INCOMPATIBLE_PAIRS: [string, string][] = [
  [INTERVAL, PERIOD_AGGREGATE],
  [QUEUE_LEVEL, AGENT_LEVEL],
  [FCR_LOOKBACK, OPERATIONAL],
  [INBOUND, OUTBOUND],
  [VOICE, DIGITAL],
];

const INTERVAL_GROUP_BYS = new Set(["hour"]);
const PERIOD_GROUP_BYS = new Set(["date", "week", "month"]);

function pairKey(a: string, b: string): string {
  return [a, b].sort().join("|");
}

function tagsConflict(left: Set<string>, right: Set<string>, catalog?: MetricCatalogResponse): ReportCompatibilityIssue | null {
  const explanations = catalog?.compatibility?.pair_explanations ?? {};
  const familyLabels = catalog?.compatibility?.families ?? {};

  for (const [a, b] of INCOMPATIBLE_PAIRS) {
    if (left.has(a) && right.has(b)) {
      return {
        code: "metric_family_conflict",
        family_a: a,
        family_b: b,
        label_family_a: familyLabels[a] ?? a,
        label_family_b: familyLabels[b] ?? b,
        explanation:
          explanations[pairKey(a, b)] ??
          "These metrics belong to incompatible reporting families and cannot be combined.",
      };
    }
  }
  return null;
}

function metricMap(catalog?: MetricCatalogResponse): Map<string, MetricCatalogEntry> {
  const map = new Map<string, MetricCatalogEntry>();
  for (const category of catalog?.categories ?? []) {
    for (const metric of category.metrics) {
      map.set(metric.id, metric);
    }
  }
  return map;
}

function metricTags(metric: MetricCatalogEntry | undefined): Set<string> {
  return new Set(metric?.report_tags ?? []);
}

export function validateReportSelection(
  metricIds: string[],
  groupBy: string,
  catalog?: MetricCatalogResponse
): ReportCompatibilityIssue[] {
  const map = metricMap(catalog);
  const metrics = metricIds.filter((id) => map.has(id));
  const issues: ReportCompatibilityIssue[] = [];
  const tagMap = new Map(metrics.map((id) => [id, metricTags(map.get(id))]));
  const allTags = new Set<string>();
  for (const tags of tagMap.values()) {
    for (const tag of tags) allTags.add(tag);
  }

  for (let i = 0; i < metrics.length; i += 1) {
    for (let j = i + 1; j < metrics.length; j += 1) {
      const leftId = metrics[i];
      const rightId = metrics[j];
      const conflict = tagsConflict(tagMap.get(leftId) ?? new Set(), tagMap.get(rightId) ?? new Set(), catalog);
      if (conflict) {
        issues.push({
          ...conflict,
          metric_a: leftId,
          metric_b: rightId,
          label_a: map.get(leftId)?.label ?? leftId,
          label_b: map.get(rightId)?.label ?? rightId,
        });
      }
    }
  }

  const normalizedGroupBy = groupBy === "summary" || !groupBy ? "summary" : groupBy;

  if (INTERVAL_GROUP_BYS.has(normalizedGroupBy) && allTags.has(PERIOD_AGGREGATE)) {
    issues.push({
      code: "group_by_interval_conflict",
      group_by: normalizedGroupBy,
      explanation:
        "Grouping by hour requires interval-based metrics only. Remove period aggregate KPIs such as monthly Service Level or weighted AHT.",
    });
  }
  if (PERIOD_GROUP_BYS.has(normalizedGroupBy) && allTags.has(INTERVAL)) {
    issues.push({
      code: "group_by_period_conflict",
      group_by: normalizedGroupBy,
      explanation:
        "Daily, weekly, and monthly grouping cannot include interval or heatmap metrics. Use Summary with the interval control instead.",
    });
  }
  if (normalizedGroupBy === "agent" && allTags.has(QUEUE_LEVEL)) {
    issues.push({
      code: "group_by_agent_queue_metrics",
      group_by: normalizedGroupBy,
      explanation:
        "Agent grouping cannot be used with queue-level metrics. Queue SLA and abandonment track the customer journey, not individual agents.",
    });
  }
  if (normalizedGroupBy === "queue" && allTags.has(AGENT_LEVEL)) {
    issues.push({
      code: "group_by_queue_agent_metrics",
      group_by: normalizedGroupBy,
      explanation:
        "Queue grouping cannot be used with agent-level metrics such as occupancy or agent ranking.",
    });
  }
  if (normalizedGroupBy === "campaign" && allTags.has(INBOUND) && !allTags.has(OUTBOUND)) {
    issues.push({
      code: "group_by_campaign_inbound",
      group_by: normalizedGroupBy,
      explanation: "Campaign grouping is only compatible with outbound dialler metrics.",
    });
  }
  if (normalizedGroupBy === "campaign" && allTags.has(INBOUND) && allTags.has(OUTBOUND)) {
    issues.push({
      code: "group_by_campaign_mixed_direction",
      group_by: normalizedGroupBy,
      explanation: "Campaign reports must use outbound metrics only.",
    });
  }

  return issues;
}

export function canAddReportMetric(
  selectedMetricIds: string[],
  candidateId: string,
  groupBy: string,
  catalog?: MetricCatalogResponse
): { allowed: boolean; reason?: string } {
  if (selectedMetricIds.includes(candidateId)) {
    return { allowed: true };
  }
  const issues = validateReportSelection([...selectedMetricIds, candidateId], groupBy, catalog);
  if (issues.length === 0) {
    return { allowed: true };
  }
  const issue = issues[0];
  if (issue.code === "metric_family_conflict" && issue.label_a && issue.label_b) {
    return {
      allowed: false,
      reason: `Cannot combine ${issue.label_a} with ${issue.label_b}. ${issue.explanation}`,
    };
  }
  return { allowed: false, reason: issue.explanation };
}

export function activeReportFamilies(
  selectedMetricIds: string[],
  catalog?: MetricCatalogResponse
): string[] {
  const map = metricMap(catalog);
  const families = new Set<string>();
  for (const id of selectedMetricIds) {
    for (const tag of metricTags(map.get(id))) {
      families.add(tag);
    }
  }
  const labels = catalog?.compatibility?.families ?? {};
  return [...families].map((family) => labels[family] ?? family);
}

export function filterCompatibleGroupByOptions(
  selectedMetricIds: string[],
  catalog?: MetricCatalogResponse
): Set<string> | null {
  if (selectedMetricIds.length === 0) return null;
  const issuesByGroup = (groupBy: string) => validateReportSelection(selectedMetricIds, groupBy, catalog);
  const allowed = new Set<string>();
  for (const option of catalog?.group_by_options ?? []) {
    if (issuesByGroup(option.id).every((issue) => !issue.code.startsWith("group_by_"))) {
      allowed.add(option.id);
    }
  }
  return allowed;
}

export function hasIntervalMetrics(
  selectedMetricIds: string[],
  catalog?: MetricCatalogResponse
): boolean {
  const map = metricMap(catalog);
  return selectedMetricIds.some((id) => {
    const metric = map.get(id);
    if (!metric) return false;
    return (
      metric.unit === "trend" ||
      metric.unit === "heatmap" ||
      metric.report_tags?.includes("interval") === true
    );
  });
}

export function hasTrendMetrics(
  selectedMetricIds: string[],
  catalog?: MetricCatalogResponse
): boolean {
  const map = metricMap(catalog);
  return selectedMetricIds.some((id) => {
    const metric = map.get(id);
    return metric?.unit === "trend";
  });
}
