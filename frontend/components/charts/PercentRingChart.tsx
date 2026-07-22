"use client";

import BklitRingChart from "./ring-chart";
import { Ring } from "./ring";
import { RingCenter } from "./ring-center";
import { formatPercent } from "@/lib/utils";
import { percentRateColor } from "./chart-data-utils";

type Props = {
  value: number;
  title: string;
  max?: number;
  size?: number;
  loading?: boolean;
};

export function PercentRingChart({ value, title, max = 100, size = 148, loading }: Props) {
  const color = percentRateColor(value);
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
        <div style={{ width: size, height: size }}>
          <BklitRingChart
            data={[{ label: title, value, maxValue: max, color }]}
            size={size}
            strokeWidth={12}
            baseInnerRadius={size * 0.34}
          >
            <Ring index={0} color={color} />
            <RingCenter defaultLabel={title} suffix="%" />
          </BklitRingChart>
        </div>
      </div>
    </div>
  );
}
