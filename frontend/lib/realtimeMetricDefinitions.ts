export type RealtimeMetricDefinition = {
  key: string;
  label: string;
  group: string;
};

export const REALTIME_METRIC_DEFINITIONS: RealtimeMetricDefinition[] = [
  { key: "calls_offered", label: "Calls Offered", group: "Volume" },
  { key: "calls_answered", label: "Calls Answered", group: "Volume" },
  { key: "calls_active", label: "Active Calls", group: "Volume" },
  { key: "queued_now", label: "Waiting", group: "Volume" },
  { key: "calls_today", label: "All Today", group: "Volume" },
  { key: "calls_abandoned", label: "Calls Abandoned", group: "Volume" },
  { key: "true_abandon_rate", label: "True Abandon Rate", group: "Abandonment" },
  { key: "true_abandoned", label: "True Abandoned", group: "Abandonment" },
  { key: "short_abandoned", label: "Short Abandoned", group: "Abandonment" },
  { key: "max_abandon_wait", label: "Max Abandon Wait", group: "Abandonment" },
  { key: "abandon_rate_today", label: "Abandon Rate (Historical)", group: "Abandonment" },
  { key: "avg_handle_time_today", label: "Avg Handle Time", group: "Speed and Efficiency" },
  { key: "avg_speed_of_answer", label: "Avg Speed of Answer", group: "Speed and Efficiency" },
  { key: "service_level_realtime", label: "Service Level (Live)", group: "Service Level" },
  { key: "answered_within_service_level", label: "Answered Within Service Level", group: "Service Level" },
  { key: "sla_today", label: "SLA Today (Historical)", group: "Service Level" },
  { key: "agents_enabled", label: "Enabled", group: "Agents" },
  { key: "agents_available", label: "Available", group: "Agents" },
  { key: "agents_occupied_approx", label: "On Call", group: "Agents" },
  { key: "agents_in_acw_approx", label: "Not Available", group: "Agents" },
];

/** Metrics excluded from user-configurable threshold colours (e.g. SLA Achievement banner). */
export const THRESHOLD_EXCLUDED_METRIC_KEYS = new Set(["sla_today"]);

export const REALTIME_THRESHOLD_METRIC_DEFINITIONS = REALTIME_METRIC_DEFINITIONS.filter(
  (metric) => !THRESHOLD_EXCLUDED_METRIC_KEYS.has(metric.key)
);

export const REALTIME_METRIC_KEYS = REALTIME_METRIC_DEFINITIONS.map((metric) => metric.key);
