"use client";

import { cn, formatDuration, formatPercent, formatScore } from "@/lib/utils";
import { Skeleton } from "@/components/ui/Skeleton";
import { TrendingDown, TrendingUp } from "lucide-react";
import { Line, LineChart as SparkLine, ResponsiveContainer } from "recharts";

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

function statusColor(value: number, threshold?: KpiThreshold): string {
  if (!threshold) return "from-brand-500/20 to-accent/10";
  const { good, warn, higherIsBetter = true } = threshold;
  const goodOk = higherIsBetter ? value >= good : value <= good;
  const warnOk = higherIsBetter ? value >= warn : value <= warn;
  if (goodOk) return "from-good/20 to-good/5";
  if (warnOk) return "from-warn/20 to-warn/5";
  return "from-critical/20 to-critical/5";
}

function statusBorder(value: number, threshold?: KpiThreshold): string {
  if (!threshold) return "border-slate-200/80 dark:border-slate-700/60";
  const { good, warn, higherIsBetter = true } = threshold;
  const goodOk = higherIsBetter ? value >= good : value <= good;
  const warnOk = higherIsBetter ? value >= warn : value <= warn;
  if (goodOk) return "border-good/30";
  if (warnOk) return "border-warn/30";
  return "border-critical/30";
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
      <div className="card card-padding">
        <Skeleton className="h-4 w-28" />
        <Skeleton className="mt-4 h-9 w-36" />
        <Skeleton className="mt-3 h-4 w-24" />
      </div>
    );
  }

  const trendUp = trendDirection === "up";
  const trendGood = threshold?.higherIsBetter !== false ? trendUp : !trendUp;

  return (
    <div
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      onClick={onClick}
      onKeyDown={(e) => e.key === "Enter" && onClick?.()}
      className={cn(
        "card card-padding relative overflow-hidden transition-all duration-200",
        statusBorder(value, threshold),
        onClick && "card-interactive cursor-pointer"
      )}
      aria-label={`${title}: ${formatValue(value, unit)}`}
    >
      <div
        className={cn(
          "pointer-events-none absolute inset-0 bg-gradient-to-br opacity-60",
          statusColor(value, threshold)
        )}
        aria-hidden
      />
      <div className="relative">
        <p className="text-sm font-medium text-slate-600 dark:text-slate-400">{title}</p>
        <p className="kpi-value mt-2">{formatValue(value, unit)}</p>
        {trend !== undefined && (
          <p
            className={cn(
              "mt-2 inline-flex items-center gap-1 text-xs font-semibold",
              trendGood ? "text-good" : "text-critical"
            )}
          >
            {trendUp ? <TrendingUp className="h-3.5 w-3.5" /> : <TrendingDown className="h-3.5 w-3.5" />}
            {Math.abs(trend).toFixed(1)}% {trendLabel}
          </p>
        )}
        {sparklineData && sparklineData.length > 0 && (
          <div className="mt-3 h-12" aria-hidden>
            <ResponsiveContainer width="100%" height="100%">
              <SparkLine data={sparklineData}>
                <Line type="monotone" dataKey="value" stroke="#1A3A6B" strokeWidth={2} dot={false} />
              </SparkLine>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
}
