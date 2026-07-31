export const BRAND_CHART_COLORS = [
  "#1a7ac1",
  "#4ebdef",
  "#35a8db",
  "#f59e0b",
  "#ef4444",
  "#8b5cf6",
];

export const COMPACT_CHART_MARGIN = { top: 20, right: 16, bottom: 28, left: 36 };

export type ChartMargin = { top: number; right: number; bottom: number; left: number };

export function getBarCategoryLabels(data: BarPoint[]): string[] {
  return [
    ...new Set(
      data.map((row) =>
        row.label ||
        (row.timestamp
          ? new Date(row.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
          : "")
      )
    ),
  ];
}

/** Layout tuned for historical report bar charts (category labels, multi-series). */
export function computeReportBarLayout(
  data: BarPoint[],
  options?: { multiSeries?: boolean }
): { horizontal: boolean; height: number; margin: ChartMargin; categoryCount: number } {
  const labels = getBarCategoryLabels(data);
  const categoryCount = labels.length;
  const longestLabel = labels.reduce((max, label) => Math.max(max, label.length), 0);
  const multiSeries = options?.multiSeries ?? false;

  const horizontal = categoryCount > 6 || (categoryCount > 4 && longestLabel > 12);

  if (horizontal) {
    const leftMargin = Math.min(220, Math.max(96, longestLabel * 7 + 20));
    const rowHeight = multiSeries ? 46 : 38;
    const height = Math.max(280, Math.min(640, categoryCount * rowHeight + 80));
    return {
      horizontal: true,
      height,
      margin: { top: 16, right: 24, bottom: 32, left: leftMargin },
      categoryCount,
    };
  }

  const bottomMargin = categoryCount > 8 ? 52 : longestLabel > 14 ? 44 : 36;
  const height = categoryCount > 10 ? 340 : 300;
  return {
    horizontal: false,
    height,
    margin: { top: 16, right: 20, bottom: bottomMargin, left: 48 },
    categoryCount,
  };
}

export function computeReportLineLayout(data: LinePoint[]): { height: number; margin: ChartMargin } {
  const pointCount = data.length;
  const seriesCount = new Set(data.map((d) => d.series ?? "value")).size;
  const height = pointCount > 24 ? 340 : 300;
  const bottomMargin = pointCount > 16 ? 40 : 32;
  const legendSpace = seriesCount > 1 ? 8 : 0;
  return {
    height: height + legendSpace,
    margin: { top: 16, right: 20, bottom: bottomMargin, left: 48 },
  };
}

export type LinePoint = { timestamp: string; value: number; series?: string };
export type BarPoint = { label: string; value: number; series?: string; timestamp?: string };

export function parseChartDate(value: string): Date {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? new Date() : parsed;
}

/** Collapse equivalent instants so multi-series pivots merge on one x bucket. */
export function normalizeLineTimestampKey(timestamp: string): string {
  return String(parseChartDate(timestamp).getTime());
}

export function pivotLineSeries(data: LinePoint[]) {
  const seriesKeys = [...new Set(data.map((d) => d.series ?? "value"))];
  const pivoted = data.reduce<Record<string, Record<string, number | string | Date>>>((acc, row) => {
    const series = row.series ?? "value";
    const bucketKey = normalizeLineTimestampKey(row.timestamp);
    if (!acc[bucketKey]) {
      acc[bucketKey] = { date: parseChartDate(row.timestamp) };
    }
    acc[bucketKey][series] = row.value;
    return acc;
  }, {});

  const rows = Object.values(pivoted).sort(
    (a, b) => (a.date as Date).getTime() - (b.date as Date).getTime()
  );

  return {
    seriesKeys,
    rows,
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
