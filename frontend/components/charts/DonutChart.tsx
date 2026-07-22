"use client";

import BklitPieChart from "./pie-chart";
import { PieSlice } from "./pie-slice";
import { PieCenter } from "./pie-center";
import type { PieData } from "./pie-context";
import { GlassCard } from "@/components/ui/GlassCard";
import { BRAND_CHART_COLORS } from "./chart-data-utils";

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

export function DonutChart({
  data,
  title,
  centerLabel,
  centerValue,
  height = 240,
  hideHeader,
  loading,
}: Props) {
  const pieData: PieData[] = data.map((item, index) => ({
    label: item.label,
    value: item.value,
    color: item.color ?? BRAND_CHART_COLORS[index % BRAND_CHART_COLORS.length],
  }));

  const summaryId = `donut-${title.replace(/\s/g, "-")}`;
  const summaryText = `${title}: donut chart with ${data.length} segments — ${data
    .map((d) => `${d.label} ${d.value}`)
    .join(", ")}.`;

  if (loading) {
    return (
      <GlassCard className={hideHeader ? "relative overflow-hidden p-0 shadow-none" : "relative overflow-hidden"}>
        {!hideHeader && <h3 className="font-semibold">{title}</h3>}
        <div style={{ height }} className="animate-pulse rounded bg-slate-100 dark:bg-slate-800" />
      </GlassCard>
    );
  }

  return (
    <GlassCard className={hideHeader ? "relative overflow-hidden p-0 shadow-none" : "relative overflow-hidden"}>
      {!hideHeader && <h3 className="font-semibold">{title}</h3>}
      <p id={summaryId} className="sr-only">
        {summaryText}
      </p>
      <div
        style={{ height, width: "100%" }}
        className="relative min-h-0 overflow-hidden focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        aria-label={`${title} chart`}
        aria-describedby={summaryId}
        role="img"
        tabIndex={0}
      >
        <BklitPieChart data={pieData} innerRadius={0.62} className="h-full w-full">
          {pieData.map((slice, index) => (
            <PieSlice key={slice.label} index={index} />
          ))}
          {!centerValue ? <PieCenter defaultLabel={centerLabel ?? "Total"} /> : null}
        </BklitPieChart>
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
