"use client";

import { cn, formatDuration, formatPercent, formatScore } from "@/lib/utils";
import { Skeleton } from "@/components/ui/Skeleton";
import {
  Line,
  LineChart as SparkLine,
  ResponsiveContainer,
} from "recharts";

export type KpiThreshold = { good: number; warn: number; higherIsBetter?: boolean };

type Props = {
  title: string;
  value: number;
  unit?: "percent" | "seconds" | "score" | "count";
  trend?: number;
  trendDirection?: "up" | "down";
  trendLabel?: string;
  sparklineData?: { value: number }[];
  threshold?: KpiThreshold;
  loading?: boolean;
  onClick?: () => void;
};

function formatValue(value: number, unit?: Props["unit"]) {
  if (unit === "percent") return formatPercent(value);
  if (unit === "seconds") return formatDuration(value);
  if (unit === "score") return formatScore(value);
  return Math.round(value).toLocaleString();
}

function borderColor(value: number, threshold?: KpiThreshold): string {
  if (!threshold) return "border-slate-200 dark:border-slate-700";
  const { good, warn, higherIsBetter = true } = threshold;
  const goodOk = higherIsBetter ? value >= good : value <= good;
  const warnOk = higherIsBetter ? value >= warn : value <= warn;
  if (goodOk) return "border-good";
  if (warnOk) return "border-warn";
  return "border-critical";
}

export function KPICard({
  title,
  value,
  unit,
  trend,
  trendDirection,
  trendLabel = "vs previous period",
  sparklineData,
  threshold,
  loading,
  onClick,
}: Props) {
  if (loading) {
    return (
      <div className="rounded-lg border bg-white p-4 dark:bg-slate-900">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="mt-3 h-8 w-32" />
        <Skeleton className="mt-2 h-4 w-20" />
      </div>
    );
  }

  const trendUp = trendDirection === "up";
  const trendGood =
    threshold?.higherIsBetter !== false ? trendUp : !trendUp;

  return (
    <div
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      onClick={onClick}
      onKeyDown={(e) => e.key === "Enter" && onClick?.()}
      className={cn(
        "rounded-lg border-l-4 bg-white p-4 shadow-sm dark:bg-slate-900",
        borderColor(value, threshold),
        onClick && "cursor-pointer hover:shadow-md focus-visible:ring-2 focus-visible:ring-brand-500"
      )}
      aria-label={`${title}: ${formatValue(value, unit)}`}
    >
      <p className="text-sm font-medium text-slate-600 dark:text-slate-400">{title}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900 dark:text-white">
        {formatValue(value, unit)}
      </p>
      {trend !== undefined && (
        <p
          className={cn(
            "mt-1 text-xs font-medium",
            trendGood ? "text-good" : "text-critical"
          )}
          aria-label={`Trend ${trendUp ? "up" : "down"} ${Math.abs(trend)} percent`}
        >
          {trendUp ? "▲" : "▼"} {Math.abs(trend).toFixed(1)}% {trendLabel}
        </p>
      )}
      {sparklineData && sparklineData.length > 0 && (
        <div className="mt-2 h-10" aria-hidden>
          <ResponsiveContainer width="100%" height="100%">
            <SparkLine data={sparklineData}>
              <Line type="monotone" dataKey="value" stroke="#3b82f6" strokeWidth={2} dot={false} />
            </SparkLine>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
