export const BRAND_CHART_COLORS = [
  "#1a7ac1",
  "#4ebdef",
  "#35a8db",
  "#f59e0b",
  "#ef4444",
  "#8b5cf6",
];

export const COMPACT_CHART_MARGIN = { top: 20, right: 16, bottom: 28, left: 36 };

export type LinePoint = { timestamp: string; value: number; series?: string };
export type BarPoint = { label: string; value: number; series?: string; timestamp?: string };

export function parseChartDate(value: string): Date {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? new Date() : parsed;
}

export function pivotLineSeries(data: LinePoint[]) {
  const seriesKeys = [...new Set(data.map((d) => d.series ?? "value"))];
  const pivoted = data.reduce<Record<string, Record<string, number | string | Date>>>((acc, row) => {
    const key = row.series ?? "value";
    if (!acc[row.timestamp]) {
      acc[row.timestamp] = { date: parseChartDate(row.timestamp) };
    }
    acc[row.timestamp][key] = row.value;
    return acc;
  }, {});

  return {
    seriesKeys,
    rows: Object.values(pivoted),
  };
}

export function toBarChartRows(data: BarPoint[]) {
  const seriesKeys = [...new Set(data.map((d) => d.series ?? "value"))];
  const isMultiSeriesStacked = seriesKeys.length > 1 && seriesKeys[0] !== "default";

  if (isMultiSeriesStacked) {
    const pivoted = data.reduce<Record<string, Record<string, number | string>>>((acc, row) => {
      const label =
        row.label ||
        (row.timestamp
          ? new Date(row.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
          : "");
      const series = row.series ?? "value";
      if (!acc[label]) acc[label] = { label };
      acc[label][series] = row.value;
      return acc;
    }, {});
    return { rows: Object.values(pivoted), seriesKeys, multiSeries: true as const };
  }

  const rows = data.map((row) => ({
    label:
      row.label ||
      (row.timestamp
        ? new Date(row.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
        : ""),
    value: row.value,
  }));

  return { rows, seriesKeys: ["value"], multiSeries: false as const };
}

export function percentRateColor(value: number): string {
  if (value >= 50) return "#16a34a";
  if (value >= 25) return "#d97706";
  return "#dc2626";
}

export function gaugeFillColor(
  value: number,
  thresholds: { value: number; color: string }[]
): string {
  return [...thresholds].reverse().find((t) => value >= t.value)?.color ?? "#94a3b8";
}
