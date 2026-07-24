"use client";

import { useMemo, useState } from "react";
import BklitPieChart from "./pie-chart";
import { PieSlice } from "./pie-slice";
import { PieCenter } from "./pie-center";
import type { PieData } from "./pie-context";
import { GlassCard } from "@/components/ui/GlassCard";
import { BRAND_CHART_COLORS } from "./chart-data-utils";

export type DonutChartDatum = {
  label: string;
  value: number;
  color?: string;
  /** Optional hover explanation shown in the slice tooltip. */
  description?: string;
};

type Props = {
  data: DonutChartDatum[];
  title: string;
  centerLabel?: string;
  centerValue?: string;
  height?: number;
  hideHeader?: boolean;
  showPercentLabels?: boolean;
  loading?: boolean;
  /** When true, the chart fills the container height instead of capping at 200px. */
  fillContainer?: boolean;
};

function DonutSliceTooltip({
  item,
  total,
  showPercent,
}: {
  item: DonutChartDatum;
  total: number;
  showPercent?: boolean;
}) {
  const pct = total > 0 ? Math.round((item.value / total) * 100) : 0;

  return (
    <div
      className="pointer-events-none absolute left-1/2 top-3 z-20 w-max max-w-[min(240px,calc(100%-1.5rem))] -translate-x-1/2 rounded-lg border border-slate-200/70 bg-chart-tooltip-background px-3 py-2 text-left text-chart-tooltip-foreground shadow-card dark:border-slate-600/50"
      role="tooltip"
    >
      <div className="flex items-center gap-2">
        <span
          className="h-2.5 w-2.5 shrink-0 rounded-full"
          style={{ backgroundColor: item.color ?? "var(--chart-1)" }}
          aria-hidden
        />
        <span className="text-sm font-semibold">{item.label}</span>
      </div>
      <p className="mt-1 text-xs text-chart-tooltip-muted">
        {item.value.toLocaleString()} {item.value === 1 ? "response" : "responses"}
        {showPercent ? ` · ${pct}%` : ""}
      </p>
      {item.description ? (
        <p className="mt-1 text-xs leading-snug text-slate-600 dark:text-slate-300">{item.description}</p>
      ) : null}
    </div>
  );
}

export function DonutChart({
  data,
  title,
  centerLabel,
  centerValue,
  height = 240,
  hideHeader,
  showPercentLabels,
  loading,
  fillContainer = false,
}: Props) {
  const [hoveredIndex, setHoveredIndex] = useState<number | null>(null);

  const pieData: PieData[] = useMemo(
    () =>
      data.map((item, index) => ({
        label: item.label,
        value: item.value,
        color: item.color ?? BRAND_CHART_COLORS[index % BRAND_CHART_COLORS.length],
      })),
    [data]
  );

  const dataTotal = pieData.reduce((sum, item) => sum + item.value, 0);
  const chartData = dataTotal > 0 ? pieData : pieData.map((item) => ({ ...item, value: 1 }));
  const hoveredItem = hoveredIndex !== null ? data[hoveredIndex] : null;

  const summaryId = `donut-${title.replace(/\s/g, "-")}`;
  const summaryText = `${title}: donut chart with ${data.length} segments — ${data
    .map((d) => `${d.label} ${d.value}`)
    .join(", ")}.`;

  if (loading) {
    return (
      <GlassCard className={hideHeader ? "relative overflow-visible p-0 shadow-none" : "relative overflow-visible"}>
        {!hideHeader && <h3 className="font-semibold">{title}</h3>}
        <div style={{ height }} className="animate-pulse rounded bg-slate-100 dark:bg-slate-800" />
      </GlassCard>
    );
  }

  return (
    <GlassCard className={hideHeader ? "relative overflow-visible p-0 shadow-none" : "relative overflow-visible"}>
      {!hideHeader && <h3 className="font-semibold">{title}</h3>}
      <p id={summaryId} className="sr-only">
        {summaryText}
      </p>
      <div
        style={{ height, width: "100%" }}
        className="relative min-h-0 overflow-visible focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        aria-label={`${title} chart`}
        aria-describedby={summaryId}
        role="img"
        tabIndex={0}
      >
        <BklitPieChart
          data={chartData}
          innerRadius={0.62}
          padAngle={0.015}
          hoveredIndex={hoveredIndex}
          onHoverChange={setHoveredIndex}
          className={
            fillContainer
              ? "mx-auto aspect-square h-full max-h-[min(100%,320px)] w-full max-w-[min(100%,320px)]"
              : "mx-auto aspect-square h-full max-h-[200px] w-full max-w-[200px]"
          }
        >
          {chartData.map((slice, index) => (
            <PieSlice key={slice.label} index={index} color={slice.color} />
          ))}
          {!centerValue ? <PieCenter defaultLabel={centerLabel ?? "Total"} /> : null}
        </BklitPieChart>
        {hoveredItem ? (
          <DonutSliceTooltip item={hoveredItem} total={dataTotal} showPercent={showPercentLabels} />
        ) : null}
        {centerValue ? (
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-xl font-bold text-slate-900 dark:text-white">{centerValue}</span>
            {centerLabel ? <span className="text-xs text-slate-500 dark:text-slate-400">{centerLabel}</span> : null}
          </div>
        ) : null}
      </div>
    </GlassCard>
  );
}
