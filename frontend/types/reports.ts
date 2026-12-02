export interface ChartDataPoint {
  timestamp?: string;
  label?: string;
  value: number;
  series?: string;
  color?: string;
}

export interface ChartConfig {
  chart_type: "line" | "bar" | "donut" | "none";
  title: string;
  subtitle: string;
  x_label: string;
  y_label: string;
  data: ChartDataPoint[];
  series_count: number;
}

export interface MetricCatalogEntry {
  id: string;
  label: string;
  description: string;
  unit?: string;
  report_tags?: string[];
  aggregate_sql: boolean;
  engine_only: boolean;
  requires_queue_join: boolean;
  outbound_only: boolean;
  distribution: boolean;
}

export interface MetricCompatibilityRules {
  families: Record<string, string>;
  incompatible_pairs: string[][];
  pair_explanations: Record<string, string>;
}

export interface MetricCatalogCategory {
  name: string;
  metrics: MetricCatalogEntry[];
}

export type TrendInterval = "30min" | "hour" | "day" | "week";

export interface MetricCatalogResponse {
  categories: MetricCatalogCategory[];
  total_count: number;
  compatibility?: MetricCompatibilityRules;
  group_by_options: { id: string; label: string }[];
  trend_interval_options?: { id: TrendInterval; label: string }[];
}

export interface ReportFilters {
  agent_ids?: string[];
  queue_ids?: string[];
  channels?: string[];
  connector_ids?: string[];
  campaign_ids?: string[];
}

export interface ReportSchedule {
  enabled?: boolean;
  frequency?: "daily" | "weekly" | "monthly";
  time?: string;
  day_of_week?: number;
  day_of_month?: number;
  recipients?: string[];
  format?: "csv" | "xlsx" | "pdf";
}

export type ReportDisplayMode = "table" | "chart" | "both";

export interface ReportConfig {
  metrics: string[];
  group_by: string | null;
  date_range: { date_from: string; date_to: string };
  filters?: ReportFilters;
  compare_previous?: boolean;
  trend_interval?: TrendInterval;
  display_mode?: ReportDisplayMode;
  /** Service Level calculation for this report; omitted = tenant default. */
  service_level_method?: "answered" | "offered" | "offered_minus_short";
}

export interface ReportTemplate {
  template_id: string;
  name: string;
  description: string;
  config: {
    metrics: string[];
    group_by: string | null;
    trend_interval?: TrendInterval;
    display_mode?: ReportDisplayMode;
  };
}
