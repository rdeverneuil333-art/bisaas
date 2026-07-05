"use client";

import {
  CartesianGrid,
  Legend,
  Line,
  LineChart as ReLineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Skeleton } from "@/components/ui/Skeleton";

export type LinePoint = { timestamp: string; value: number; series?: string };

type Props = {
  data: LinePoint[];
  title: string;
  subtitle?: string;
  xLabel?: string;
  yLabel?: string;
  height?: number;
  colors?: string[];
  showLegend?: boolean;
  loading?: boolean;
  hideHeader?: boolean;
};

export function LineChart({
  data,
  title,
  subtitle,
  height = 280,
  colors = ["#2563eb", "#16a34a"],
  showLegend = true,
  loading,
  hideHeader,
}: Props) {
  const summaryId = `chart-summary-${title.replace(/\s/g, "-")}`;
  const seriesKeys = [...new Set(data.map((d) => d.series ?? "default"))];
  const pivoted = data.reduce<Record<string, Record<string, number | string>>>((acc, row) => {
    const key = row.series ?? "default";
    if (!acc[row.timestamp]) acc[row.timestamp] = { timestamp: row.timestamp };
    acc[row.timestamp][key] = row.value;
    return acc;
  }, {});
  const chartData = Object.values(pivoted);

  if (loading) {
    return (
      <div className="rounded-lg border bg-white p-4 dark:bg-slate-900">
        <Skeleton className="h-5 w-40" />
        <Skeleton className="mt-2 h-4 w-56" />
        <Skeleton className="mt-4" style={{ height }} />
      </div>
    );
  }

  return (
    <div className={hideHeader ? "" : "rounded-lg border bg-white p-4 dark:bg-slate-900"}>
      {!hideHeader && (
        <>
          <h3 className="text-base font-semibold text-slate-900 dark:text-white">{title}</h3>
          {subtitle && (
            <p className="text-xs text-slate-500 dark:text-slate-400">{subtitle}</p>
          )}
        </>
      )}
      <p id={summaryId} className="sr-only">
        Line chart showing {title}. {data.length} data points across{" "}
        {seriesKeys.length > 1 ? `${seriesKeys.length} series` : "one series"}.
      </p>
      <div
        style={{ height }}
        aria-label={`${title} chart`}
        aria-describedby={summaryId}
        role="img"
        tabIndex={0}
        className="focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
      >
        <ResponsiveContainer width="100%" height="100%">
          <ReLineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" className="opacity-30" />
            <XAxis dataKey="timestamp" tick={{ fontSize: 11 }} />
            <YAxis tick={{ fontSize: 11 }} />
            <Tooltip />
            {showLegend && <Legend />}
            {seriesKeys.map((s, i) => (
              <Line
                key={s}
                type="monotone"
                dataKey={s}
                stroke={colors[i % colors.length]}
                strokeWidth={2}
                dot={false}
              />
            ))}
          </ReLineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
