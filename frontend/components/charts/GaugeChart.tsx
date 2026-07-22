"use client";

import { Gauge } from "./gauge";
import { gaugeFillColor } from "./chart-data-utils";

type Threshold = { value: number; color: string };

type Props = {
  value: number;
  min: number;
  max: number;
  thresholds: Threshold[];
  label: string;
  size?: number;
  showTrack?: boolean;
};

export function GaugeChart({
  value,
  min,
  max,
  thresholds,
  label,
  size = 160,
}: Props) {
  const pct = Math.min(100, Math.max(0, ((value - min) / (max - min)) * 100));
  const fill = gaugeFillColor(value, thresholds);
  const summaryId = `gauge-${label.replace(/\s/g, "-")}`;

  return (
    <div
      className="flex flex-col items-center justify-center py-2"
      aria-label={`${label}: ${value} out of ${max}`}
      aria-describedby={summaryId}
      role="img"
      tabIndex={0}
    >
      <p id={summaryId} className="sr-only">
        Gauge chart for {label}. Current value {value.toFixed(2)} on a scale from {min} to {max}.
      </p>
      <Gauge
        value={pct}
        centerValue={value}
        defaultLabel={label}
        activeFill={fill}
        width={size}
        height={Math.round(size * 0.72)}
        minWidth={size}
      />
    </div>
  );
}
