"use client";

import { Info } from "lucide-react";
import { cn } from "@/lib/utils";
import { GlassCard } from "@/components/ui/GlassCard";
import { AnimatedMetricValue, type MetricDisplayFormat } from "./AnimatedMetricValue";
import { tierValueClass, type TierColor } from "@/lib/realtimeMetricAlerts";

type Props = {
  title: string;
  value: number | null | undefined;
  format?: MetricDisplayFormat;
  showDashWhenEmpty?: boolean;
  subtitle?: string;
  valueClassName?: string;
  tooltip?: string;
  tierColor?: TierColor | null;
};

export function LiveMetricTile({
  title,
  value,
  format = "count",
  showDashWhenEmpty,
  subtitle,
  valueClassName,
  tooltip,
  tierColor,
}: Props) {
  return (
    <GlassCard
      glassSize="sm"
      className="flex h-full min-h-[6.5rem] min-w-0 flex-col shadow-sm"
    >
      <div className="flex min-w-0 items-start justify-between gap-1.5">
        <p className="min-w-0 flex-1 text-[11px] font-semibold uppercase leading-snug tracking-wide text-slate-500 dark:text-slate-400">
          {title}
        </p>
        {tooltip ? (
          <span className="group/tip relative inline-flex shrink-0">
            <button
              type="button"
              className="rounded-full p-0.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800 dark:hover:text-slate-200"
              aria-label={tooltip}
            >
              <Info className="h-3.5 w-3.5" aria-hidden />
            </button>
            <span
              role="tooltip"
              className="pointer-events-none absolute bottom-full right-0 z-50 mb-2 hidden w-52 rounded-lg border border-slate-700/20 bg-slate-900 px-2.5 py-2 text-left text-[11px] font-normal normal-case leading-snug text-white shadow-lg group-hover/tip:block group-focus-within/tip:block"
            >
              {tooltip}
            </span>
          </span>
        ) : null}
      </div>
      <div className="mt-1.5 flex flex-1 flex-col justify-center">
        <AnimatedMetricValue
          value={value}
          format={format}
          showDashWhenEmpty={showDashWhenEmpty}
          className={cn(
            "tabular-nums text-xl font-semibold",
            tierValueClass(tierColor) ?? valueClassName
          )}
        />
      </div>
      <p
        className={cn(
          "mt-1 min-h-[2rem] text-[11px] leading-snug text-slate-500",
          !subtitle && "invisible"
        )}
      >
        {subtitle ?? "Placeholder"}
      </p>
    </GlassCard>
  );
}
