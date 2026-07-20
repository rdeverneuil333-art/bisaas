import type { MetricCatalogEntry } from "@/types/reports";

export type MetricPreset = {
  id: string;
  label: string;
  description: string;
  metrics: string[];
};

export const METRIC_PRESETS: MetricPreset[] = [
  {
    id: "executive",
    label: "Executive Snapshot",
    description: "Leadership view across volume, SLA, and CX.",
    metrics: [
      "total_interactions",
      "abandon_rate",
      "true_abandon_rate",
      "avg_handle_time",
      "service_level",
      "csat_avg",
      "nps_score",
      "throughput_per_hour",
    ],
  },
  {
    id: "queue-sla",
    label: "Queue & SLA",
    description: "Inbound demand, answer performance, and SLA compliance.",
    metrics: [
      "calls_offered",
      "calls_answered",
      "answer_rate",
      "abandon_rate",
      "true_abandon_rate",
      "avg_speed_of_answer",
      "service_level",
      "sla_compliance",
      "longest_wait_time",
    ],
  },
  {
    id: "agent-scorecard",
    label: "Agent Scorecard",
    description: "Productivity and quality metrics per agent.",
    metrics: [
      "total_interactions",
      "contacts_per_hour",
      "avg_handle_time",
      "avg_talk_time",
      "avg_wrap_time",
      "transfer_rate",
      "agent_csat_avg",
      "escalation_rate",
    ],
  },
  {
    id: "customer-experience",
    label: "Customer Experience",
    description: "Satisfaction, loyalty, and repeat-contact signals.",
    metrics: [
      "csat_avg",
      "csat_response_count",
      "survey_response_rate",
      "nps_score",
      "nps_promoters",
      "nps_detractors",
      "fcr_rate",
      "repeat_contact_rate",
    ],
  },
  {
    id: "outbound",
    label: "Outbound Campaign",
    description: "Dialler productivity and conversion outcomes.",
    metrics: [
      "total_dials",
      "contacts_reached",
      "contact_rate",
      "right_party_contact_rate",
      "conversion_rate",
      "callbacks_set",
      "dials_per_hour",
      "avg_outbound_handle_time",
    ],
  },
  {
    id: "intraday-trends",
    label: "Intraday Trends",
    description: "Time-series patterns for staffing and monitoring.",
    metrics: ["volume_trend", "aht_trend", "abandon_rate_trend", "sla_trend", "volume_heatmap"],
  },
];

export type MetricFilterKind = "all" | "kpi" | "rate" | "trend" | "outbound";

export function matchesMetricFilter(metric: MetricCatalogEntry, filter: MetricFilterKind): boolean {
  if (filter === "all") return true;
  if (filter === "outbound") return metric.outbound_only;
  if (filter === "trend") return metric.unit === "trend" || metric.unit === "heatmap";
  if (filter === "rate") return metric.unit === "percent";
  if (filter === "kpi") {
    return !metric.outbound_only && metric.unit !== "trend" && metric.unit !== "heatmap" && !metric.distribution;
  }
  return true;
}

export const UNIT_LABELS: Record<string, string> = {
  count: "Count",
  percent: "Rate",
  seconds: "Time",
  score: "Score",
  trend: "Trend",
  distribution: "Distribution",
  heatmap: "Heatmap",
  list: "Breakdown",
};
