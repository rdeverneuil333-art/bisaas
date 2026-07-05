"use client";

import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

type Props = {
  data: { label: string; value: number; color?: string }[];
  title: string;
  centerLabel?: string;
  centerValue?: string;
  height?: number;
  hideHeader?: boolean;
  showPercentLabels?: boolean;
  loading?: boolean;
};

const DEFAULT_COLORS = ["#1A3A6B", "#2563eb", "#3b82f6", "#60a5fa", "#93c5fd", "#cbd5e1"];

export function DonutChart({
  data,
  title,
  centerLabel,
  centerValue,
  height = 240,
  hideHeader,
  showPercentLabels,
  loading,
}: Props) {
  const total = data.reduce((s, d) => s + d.value, 0) || 1;
  const chartData = data.map((d, i) => ({
    ...d,
    color: d.color ?? DEFAULT_COLORS[i % DEFAULT_COLORS.length],
    pct: ((d.value / total) * 100).toFixed(0),
  }));

  const summaryId = `donut-${title.replace(/\s/g, "-")}`;
  const summaryText = `${title}: donut chart with ${data.length} segments — ${data
    .map((d) => `${d.label} ${d.value}`)
    .join(", ")}.`;

  if (loading) {
    return (
      <div className={hideHeader ? "relative" : "relative rounded-lg border bg-white p-4 dark:bg-slate-900"}>
        {!hideHeader && <h3 className="font-semibold">{title}</h3>}
        <div style={{ height }} className="animate-pulse rounded bg-slate-100 dark:bg-slate-800" />
      </div>
    );
  }

  return (
    <div className={hideHeader ? "relative" : "relative rounded-lg border bg-white p-4 dark:bg-slate-900"}>
      {!hideHeader && <h3 className="font-semibold">{title}</h3>}
      <p id={summaryId} className="sr-only">
        {summaryText}
      </p>
      <div
        style={{ height }}
        className="relative focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        aria-label={`${title} chart`}
        aria-describedby={summaryId}
        role="img"
        tabIndex={0}
      >
        <ResponsiveContainer>
          <PieChart>
            <Pie
              data={chartData}
              dataKey="value"
              nameKey="label"
              innerRadius="60%"
              outerRadius="80%"
              label={
                showPercentLabels
                  ? (entry: { value?: number }) => {
                      const v = Number(entry.value ?? 0);
                      return `${((v / total) * 100).toFixed(0)}%`;
                    }
                  : false
              }
            >
              {chartData.map((d) => (
                <Cell key={d.label} fill={d.color} />
              ))}
            </Pie>
            <Tooltip />
          </PieChart>
        </ResponsiveContainer>
        {(centerLabel || centerValue) && (
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            {centerValue && <span className="text-xl font-bold">{centerValue}</span>}
            {centerLabel && <span className="text-xs text-slate-500">{centerLabel}</span>}
          </div>
        )}
      </div>
    </div>
  );
}
