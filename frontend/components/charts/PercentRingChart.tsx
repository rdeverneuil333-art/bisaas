"use client";

import { formatPercent } from "@/lib/utils";

type Props = {
  value: number;
  title: string;
  max?: number;
  size?: number;
  loading?: boolean;
};

function rateColor(value: number): string {
  if (value >= 50) return "#16a34a";
  if (value >= 25) return "#d97706";
  return "#dc2626";
}

export function PercentRingChart({ value, title, max = 100, size = 148, loading }: Props) {
  const pct = Math.min(1, Math.max(0, value / max));
  const strokeWidth = 12;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - pct);
  const color = rateColor(value);
  const summaryId = `percent-ring-${title.replace(/\s/g, "-")}`;

  if (loading) {
    return (
      <div className="flex min-h-[220px] flex-col">
        <p className="text-sm font-medium text-slate-600 dark:text-slate-400">{title}</p>
        <div className="flex flex-1 items-center justify-center">
          <div
            className="animate-pulse rounded-full bg-slate-100 dark:bg-slate-800"
            style={{ width: size, height: size }}
          />
        </div>
      </div>
    );
  }

  return (
    <div
      className="flex min-h-[220px] flex-col"
      aria-label={`${title}: ${formatPercent(value)}`}
      aria-describedby={summaryId}
      role="img"
      tabIndex={0}
    >
      <p className="text-sm font-medium text-slate-600 dark:text-slate-400">{title}</p>
      <p id={summaryId} className="sr-only">
        {title} ring chart. Current value {formatPercent(value)} out of {max} percent.
      </p>
      <div className="flex flex-1 items-center justify-center">
        <div className="relative" style={{ width: size, height: size }}>
          <svg
            width={size}
            height={size}
            viewBox={`0 0 ${size} ${size}`}
            className="-rotate-90 overflow-visible focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
            aria-hidden
          >
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke="#e2e8f0"
              strokeWidth={strokeWidth}
            />
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke={color}
              strokeWidth={strokeWidth}
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={dashOffset}
            />
          </svg>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <p className="text-2xl font-bold text-slate-900 dark:text-white">{formatPercent(value)}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
