import type { HeatmapColumn } from "./heatmap-context";
import type { HeatmapLevelColors } from "./heatmap-colors";

export type HourDayHeatmapPoint = {
  hour: number;
  day: string | number;
  value: number;
};

const MON_FIRST_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;

/** Postgres/SQLite dow: 0 = Sunday … 6 = Saturday. */
export function normalizeHeatmapDow(day: string | number): number {
  if (typeof day === "number" && !Number.isNaN(day)) {
    return Math.max(0, Math.min(6, Math.trunc(day)));
  }
  const idx = MON_FIRST_LABELS.indexOf(String(day) as (typeof MON_FIRST_LABELS)[number]);
  if (idx >= 0) {
    return idx === 6 ? 0 : idx + 1;
  }
  const parsed = Number(day);
  return Number.isNaN(parsed) ? 0 : Math.max(0, Math.min(6, Math.trunc(parsed)));
}

/** Map DB dow to Mon-first row index (Mon = 0, Sun = 6). */
export function heatmapDowToRow(dow: number): number {
  return dow === 0 ? 6 : dow - 1;
}

function heatmapCellDate(row: number, hour: number): Date {
  const date = new Date(2026, 0, 5 + row, hour, 0, 0, 0);
  return date;
}

export function toHourDayHeatmapColumns(data: HourDayHeatmapPoint[]): HeatmapColumn[] {
  const lookup = new Map<string, number>();
  for (const point of data) {
    const dow = normalizeHeatmapDow(point.day);
    lookup.set(`${point.hour}-${dow}`, point.value);
  }

  return Array.from({ length: 24 }, (_, hour) => ({
    bin: hour,
    bins: Array.from({ length: 7 }, (_, row) => {
      const dow = row === 6 ? 0 : row + 1;
      return {
        count: lookup.get(`${hour}-${dow}`) ?? 0,
        bin: row,
        date: heatmapCellDate(row, hour),
      };
    }),
  }));
}

export function heatmapHourDayTooltipLabel(
  count: number,
  date: Date,
  valueSuffix = ""
): string {
  const day = MON_FIRST_LABELS[(date.getDay() + 6) % 7] ?? "Day";
  const hour = date.getHours();
  const suffix = valueSuffix ? ` ${valueSuffix}` : "";
  return `${day} ${String(hour).padStart(2, "0")}:00 — ${count.toFixed(1)}${suffix}`;
}

/** Map a metric value to legend level 0–4 relative to the dataset max. */
export function getDataRelativeHeatmapLevel(value: number, max: number): number {
  if (value <= 0) {
    return 0;
  }
  if (max <= 0) {
    return 0;
  }
  const ratio = Math.min(value / max, 1);
  if (ratio <= 0.25) {
    return 1;
  }
  if (ratio <= 0.5) {
    return 2;
  }
  if (ratio <= 0.75) {
    return 3;
  }
  return 4;
}

export function buildHourDayHeatmapValueLevel(
  data: HourDayHeatmapPoint[]
): (count: number | null | undefined) => number {
  const max = Math.max(...data.map((point) => point.value), 1);
  return (count) => getDataRelativeHeatmapLevel(count ?? 0, max);
}

export function buildThresholdHeatmapColorScale(
  levelColors: HeatmapLevelColors,
  valueLevel: (value: number) => number
): (count: number | null | undefined) => string {
  return (count) => {
    const level = valueLevel(count ?? 0);
    return levelColors[level] ?? levelColors[0];
  };
}

export function buildHourDayHeatmapColorScale(
  data: HourDayHeatmapPoint[],
  levelColors: HeatmapLevelColors
): (count: number | null | undefined) => string {
  const max = Math.max(...data.map((point) => point.value), 1);
  return buildThresholdHeatmapColorScale(levelColors, (value) =>
    getDataRelativeHeatmapLevel(value, max)
  );
}
