import type { ReportFilters } from "@/types/reports";

export interface DashboardConfig {
  metrics: string[];
  filters?: ReportFilters;
  refresh_interval_seconds?: number;
  /** Service Level calculation for this dashboard; omitted = tenant default. */
  service_level_method?: "answered" | "offered" | "offered_minus_short";
}

export interface DashboardWidget {
  metric_id: string;
  title: string;
  widget_type: "kpi_count" | "kpi_duration" | "kpi_score" | "ring" | "gauge" | "donut" | "bar";
  value: number;
  unit?: "count" | "seconds" | "score" | "percent";
  min?: number;
  max?: number;
  thresholds?: { value: number; color: string }[];
  data?: { label: string; value: number; color?: string }[];
  realtime_key?: string | null;
  service_level_method?: string | null;
  error?: boolean;
}

export interface DashboardRefreshResponse {
  dashboard_id: string;
  name: string;
  refreshed_at: string;
  date_from: string;
  date_to: string;
  refresh_interval_seconds: number;
  widgets: DashboardWidget[];
}

export interface SavedDashboard {
  dashboard_id: string;
  name: string;
  description?: string;
  config?: DashboardConfig;
  created_at?: string;
}
