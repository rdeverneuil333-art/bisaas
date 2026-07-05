"use client";

import {
  Bar,
  BarChart as ReBarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Cell,
  LabelList,
} from "recharts";
import { Skeleton } from "@/components/ui/Skeleton";

export type BarPoint = { label: string; value: number; series?: string; timestamp?: string };

const DEFAULT_COLORS = ["#2563eb", "#16a34a", "#d97706", "#dc2626", "#7c3aed", "#0891b2"];

type Props = {
  data: BarPoint[];
  title: string;
  subtitle?: string;
  horizontal?: boolean;
  stacked?: boolean;
  colors?: string[];
  height?: number;
  loading?: boolean;
  showPercentLabels?: boolean;
  hideHeader?: boolean;
};

function buildChartSummary(title: string, data: BarPoint[], stacked?: boolean): string {
  const seriesNames = [...new Set(data.map((d) => d.series).filter(Boolean))];
  if (stacked && seriesNames.length > 1) {
    return `${title}: stacked bar chart with ${seriesNames.length} series across ${data.length} data points.`;
  }
  return `${title}: bar chart showing ${data.length} categories.`;
}

export function BarChart({
  data,
  title,
  subtitle,
  horizontal,
  stacked,
  colors = DEFAULT_COLORS,
  height = 280,
  loading,
  showPercentLabels,
  hideHeader,
}: Props) {
  const seriesKeys = [...new Set(data.map((d) => d.series ?? "default"))];
  const isMultiSeriesStacked = Boolean(stacked && seriesKeys.length > 1 && seriesKeys[0] !== "default");

  const pivoted = data.reduce<Record<string, Record<string, number | string>>>((acc, row) => {
    const label =
      row.label ||
      (row.timestamp
        ? new Date(row.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
        : "");
    const series = row.series ?? "default";
    if (!acc[label]) acc[label] = { label };
    acc[label][series] = row.value;
    return acc;
  }, {});
  const stackedChartData = Object.values(pivoted);

  const total = data.reduce((s, d) => s + d.value, 0) || 1;
  const singleSeriesData = data.map((d) => ({
    ...d,
    label:
      d.label ||
      (d.timestamp
        ? new Date(d.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
        : ""),
    pct: ((d.value / total) * 100).toFixed(0),
  }));

  if (loading) {
    return (
      <div className="rounded-lg border bg-white p-4 dark:bg-slate-900">
        <Skeleton className="h-5 w-48" />
        <Skeleton className="mt-4" style={{ height }} />
      </div>
    );
  }

  const summaryId = `bar-${title.replace(/\s/g, "-")}`;
  const summaryText = buildChartSummary(title, data, stacked);

  return (
    <div className={hideHeader ? "" : "rounded-lg border bg-white p-4 dark:bg-slate-900"}>
      {!hideHeader && (
        <>
          <h3 className="text-base font-semibold">{title}</h3>
          {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
        </>
      )}
      <p id={summaryId} className="sr-only">
        {summaryText}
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
          {isMultiSeriesStacked ? (
            <ReBarChart data={stackedChartData} layout={horizontal ? "vertical" : "horizontal"}>
              <CartesianGrid strokeDasharray="3 3" />
              {horizontal ? (
                <>
                  <XAxis type="number" />
                  <YAxis dataKey="label" type="category" width={80} tick={{ fontSize: 11 }} />
                </>
              ) : (
                <>
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis />
                </>
              )}
              <Tooltip />
              <Legend />
              {seriesKeys.map((s, i) => (
                <Bar key={s} dataKey={s} stackId="stack" fill={colors[i % colors.length]} />
              ))}
            </ReBarChart>
          ) : (
            <ReBarChart data={singleSeriesData} layout={horizontal ? "vertical" : "horizontal"}>
              <CartesianGrid strokeDasharray="3 3" />
              {horizontal ? (
                <>
                  <XAxis type="number" />
                  <YAxis dataKey="label" type="category" width={80} tick={{ fontSize: 11 }} />
                </>
              ) : (
                <>
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis />
                </>
              )}
              <Tooltip />
              <Legend />
              <Bar dataKey="value" fill={colors[0]}>
                {singleSeriesData.map((_, i) => (
                  <Cell key={i} fill={colors[i % colors.length]} />
                ))}
                {showPercentLabels && (
                  <LabelList dataKey="pct" position="top" formatter={(v: string) => `${v}%`} />
                )}
              </Bar>
            </ReBarChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
}
