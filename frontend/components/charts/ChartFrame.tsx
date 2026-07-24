"use client";

import type { ReactNode } from "react";
import { Skeleton } from "@/components/ui/Skeleton";
import { GlassCard } from "@/components/ui/GlassCard";

type Props = {
  title: string;
  subtitle?: string;
  summary: string;
  height: number;
  hideHeader?: boolean;
  loading?: boolean;
  /** Rendered above the chart area without reducing plot height (e.g. series legend). */
  headerExtra?: ReactNode;
  children: ReactNode;
};

export function ChartFrame({
  title,
  subtitle,
  summary,
  height,
  hideHeader,
  loading,
  headerExtra,
  children,
}: Props) {
  const summaryId = `chart-summary-${title.replace(/\s/g, "-")}`;

  if (loading) {
    return (
      <GlassCard>
        <Skeleton className="h-5 w-40" />
        {subtitle ? <Skeleton className="mt-2 h-4 w-56" /> : null}
        <div className="mt-4" style={{ height }}>
          <Skeleton className="h-full w-full" />
        </div>
      </GlassCard>
    );
  }

  return (
    <GlassCard className={hideHeader ? "overflow-hidden p-0 shadow-none" : "overflow-hidden"}>
      {!hideHeader && (
        <>
          <h3 className="text-base font-semibold text-slate-900 dark:text-white">{title}</h3>
          {subtitle ? <p className="text-xs text-slate-500 dark:text-slate-400">{subtitle}</p> : null}
        </>
      )}
      {headerExtra}
      <p id={summaryId} className="sr-only">
        {summary}
      </p>
      <div
        style={{ height }}
        aria-label={`${title} chart`}
        aria-describedby={summaryId}
        role="img"
        tabIndex={0}
        className="relative min-h-0 overflow-hidden focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
      >
        <div className="h-full min-h-0 w-full">{children}</div>
      </div>
    </GlassCard>
  );
}
