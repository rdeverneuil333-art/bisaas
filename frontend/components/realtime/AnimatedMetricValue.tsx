"use client";

import { useEffect, useRef, useState } from "react";
import { cn, formatDuration, formatPercent } from "@/lib/utils";

export type MetricDisplayFormat = "count" | "percent" | "seconds" | "duration";

type Props = {
  value: number | null | undefined;
  format: MetricDisplayFormat;
  showDashWhenEmpty?: boolean;
  className?: string;
};

function formatMetricValue(value: number, format: MetricDisplayFormat): string {
  if (format === "percent") return formatPercent(value);
  if (format === "seconds") return `${Math.round(value)}s`;
  if (format === "duration") return formatDuration(value);
  return Math.round(value).toLocaleString();
}

export function AnimatedMetricValue({ value, format, showDashWhenEmpty, className }: Props) {
  const [display, setDisplay] = useState<number>(typeof value === "number" ? value : 0);
  const prevRef = useRef(typeof value === "number" ? value : 0);

  useEffect(() => {
    if (value == null) return;
    const start = prevRef.current;
    const end = value;
    if (start === end) {
      setDisplay(end);
      return;
    }
    const startTime = performance.now();
    const duration = 400;
    let frame: number;

    const tick = (now: number) => {
      const progress = Math.min(1, (now - startTime) / duration);
      setDisplay(start + (end - start) * progress);
      if (progress < 1) {
        frame = requestAnimationFrame(tick);
      } else {
        prevRef.current = end;
        setDisplay(end);
      }
    };

    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [value]);

  if (showDashWhenEmpty && (value == null || Number.isNaN(value))) {
    return <span className={cn("text-2xl font-semibold text-slate-900 dark:text-white", className)}>—</span>;
  }

  const numeric = typeof value === "number" && !Number.isNaN(value) ? value : 0;
  return (
    <span className={cn("text-2xl font-semibold text-slate-900 dark:text-white", className)}>
      {formatMetricValue(display, format)}
    </span>
  );
}
