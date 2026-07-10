"use client";

import { Info } from "lucide-react";
import { cn } from "@/lib/utils";
import { AnimatedMetricValue, type MetricDisplayFormat } from "./AnimatedMetricValue";
import {
  tierBorderClass,
  tierValueClass,
  type TierColor,
} from "@/lib/realtimeMetricAlerts";

type Props = {
  title: string;
  value: number | null | undefined;
  format?: MetricDisplayFormat;
  showDashWhenEmpty?: boolean;
  subtitle?: string;
  valueClassName?: string;
  tooltip?: string;
  compact?: boolean;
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
  compact,
  tierColor,
}: Props) {
  return (
    <div
      className={cn(
        "card",
        compact ? "p-3" : "card-padding",
        tierBorderClass(tierColor)
      )}
    >
      <div className="flex items-center gap-1">
        <p
          className={cn(
            "font-medium uppercase tracking-wide text-slate-500",
            compact ? "text-[10px] leading-tight" : "text-xs"
          )}
        >
          {title}
        </p>
        {tooltip ? (
          <span className="group relative">
            <Info className="h-3.5 w-3.5 text-slate-400" aria-hidden />
            <span
              role="tooltip"
              className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-2 hidden w-56 -translate-x-1/2 rounded bg-slate-800 px-2 py-1 text-xs text-white group-hover:block"
            >
              {tooltip}
            </span>
          </span>
        ) : null}
      </div>
      <div className={compact ? "mt-0.5" : "mt-1"}>
        <AnimatedMetricValue
          value={value}
          format={format}
          showDashWhenEmpty={showDashWhenEmpty}
          className={cn(
            compact ? "text-xl" : "text-2xl",
            tierValueClass(tierColor) ?? valueClassName
          )}
        />
      </div>
      {subtitle ? <p className="mt-1 text-xs text-slate-500">{subtitle}</p> : null}
    </div>
  );
}
