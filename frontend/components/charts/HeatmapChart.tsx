"use client";

import { Skeleton } from "@/components/ui/Skeleton";

export type HeatmapPoint = { hour: number; day: string; value: number };

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

type Props = {
  data: HeatmapPoint[];
  title: string;
  subtitle?: string;
  colorScale: [string, string, string];
  height?: number;
  loading?: boolean;
};

export function HeatmapChart({ data, title, subtitle, colorScale, height = 320, loading }: Props) {
  if (loading) {
    return (
      <div className="rounded-lg border bg-white p-4 dark:bg-slate-900">
        <Skeleton className="h-5 w-48" />
        <Skeleton className="mt-4" style={{ height }} />
      </div>
    );
  }

  const max = Math.max(...data.map((d) => d.value), 1);
  const cell = (hour: number, day: string) =>
    data.find((d) => d.hour === hour && d.day === day)?.value ?? 0;

  const interp = (v: number) => {
    if (v <= max * 0.33) return colorScale[0];
    if (v <= max * 0.66) return colorScale[1];
    return colorScale[2];
  };

  const summaryId = `heatmap-${title.replace(/\s/g, "-")}`;

  return (
    <div className="rounded-lg border bg-white p-4 dark:bg-slate-900">
      <h3 className="font-semibold">{title}</h3>
      {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
      <p id={summaryId} className="sr-only">
        Heatmap of {title}. Values range from 0 to {max.toFixed(1)} across hours and days of week.
      </p>
      <div
        className="overflow-x-auto focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        style={{ minHeight: height }}
        aria-label={`${title} chart`}
        aria-describedby={summaryId}
        role="img"
        tabIndex={0}
      >
        <svg width="100%" height={height} viewBox="0 0 700 320">
          {DAYS.map((day, di) =>
            Array.from({ length: 24 }, (_, hour) => {
              const v = cell(hour, day);
              return (
                <rect
                  key={`${day}-${hour}`}
                  x={60 + hour * 26}
                  y={30 + di * 38}
                  width={24}
                  height={32}
                  fill={interp(v)}
                  rx={2}
                >
                  <title>{`${day} ${hour}:00 — ${v.toFixed(1)}%`}</title>
                </rect>
              );
            })
          )}
          {DAYS.map((d, i) => (
            <text key={d} x={8} y={50 + i * 38} fontSize={11} fill="currentColor">
              {d}
            </text>
          ))}
        </svg>
      </div>
    </div>
  );
}
