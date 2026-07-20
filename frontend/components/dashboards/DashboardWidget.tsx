"use client";

import { GaugeChart } from "@/components/charts/GaugeChart";
import { DonutChart } from "@/components/charts/DonutChart";
import { BarChart } from "@/components/charts/BarChart";
import { PercentRingChart } from "@/components/charts/PercentRingChart";
import { KPICard } from "@/components/widgets/KPICard";
import { useRealtimeThresholds } from "@/components/realtime/RealtimeThresholdProvider";
import { KPI_THRESHOLDS } from "@/lib/periodCompare";
import { resolveMetricTierColor, tierValueClass, tierValueClassDark } from "@/lib/realtimeMetricAlerts";
import { cn } from "@/lib/utils";
import type { DashboardWidget } from "@/types/dashboards";

type Props = {
  widget: DashboardWidget;
  liveValue?: number;
  dark?: boolean;
};

export function DashboardWidgetCard({ widget, liveValue, dark }: Props) {
  const value = liveValue ?? widget.value;
  const threshold = KPI_THRESHOLDS[widget.metric_id];
  const realtimeThresholds = useRealtimeThresholds();
  const metricKey = widget.realtime_key ?? widget.metric_id;
  const tierColor = realtimeThresholds
    ? resolveMetricTierColor(realtimeThresholds.tierColors, metricKey)
    : null;
  const tierClass = dark ? tierValueClassDark(tierColor) : tierValueClass(tierColor);

  if (widget.widget_type === "gauge") {
    return (
      <div className={dark ? "rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur-sm" : "card card-padding"}>
        <GaugeChart
          value={value}
          min={widget.min ?? 0}
          max={widget.max ?? 5}
          thresholds={widget.thresholds ?? []}
          label={widget.title}
        />
      </div>
    );
  }

  if (widget.widget_type === "ring") {
    return (
      <div className={dark ? "rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur-sm" : "card card-padding"}>
        <PercentRingChart title={widget.title} value={value} max={widget.max ?? 100} />
      </div>
    );
  }

  if (widget.widget_type === "donut") {
    return (
      <div className={dark ? "rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur-sm" : "card card-padding"}>
        <DonutChart
          title={widget.title}
          data={widget.data ?? []}
          centerValue={String(Math.round(value))}
          centerLabel="Total"
          height={220}
          showPercentLabels
        />
      </div>
    );
  }

  if (widget.widget_type === "bar") {
    return (
      <div className={dark ? "rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur-sm" : "card card-padding"}>
        <BarChart
          title={widget.title}
          data={widget.data ?? []}
          height={220}
          horizontal={(widget.data?.length ?? 0) > 6}
        />
      </div>
    );
  }

  const unit =
    widget.widget_type === "kpi_duration"
      ? "seconds"
      : widget.widget_type === "kpi_score"
        ? "score"
        : widget.metric_id.endsWith("_rate") ||
            widget.metric_id === "service_level" ||
            widget.metric_id === "sla_compliance"
          ? "percent"
          : "count";

  if (dark) {
    const formatted =
      unit === "percent"
        ? `${value.toFixed(1)}%`
        : unit === "seconds"
          ? `${Math.round(value)}s`
          : unit === "score"
            ? value.toFixed(1)
            : Math.round(value).toLocaleString();

    return (
      <div className="rounded-2xl border border-white/10 bg-white/5 p-5 backdrop-blur-sm">
        <p className="text-[11px] font-semibold uppercase tracking-widest text-slate-400">{widget.title}</p>
        <p className={cn("font-display mt-2 text-4xl font-semibold tabular-nums", tierClass ?? "text-white")}>
          {formatted}
        </p>
      </div>
    );
  }

  return (
    <KPICard
      title={widget.title}
      value={value}
      unit={unit}
      threshold={threshold}
    />
  );
}
