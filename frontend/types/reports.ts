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
