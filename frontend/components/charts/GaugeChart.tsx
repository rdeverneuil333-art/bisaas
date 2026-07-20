"use client";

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
  showTrack = false,
}: Props) {
  const pct = Math.min(1, Math.max(0, (value - min) / (max - min)));
  const angle = pct * 180;
  const strokeWidth = 12;
  const inset = strokeWidth / 2 + 8;
  const r = size / 2 - inset;
  const cx = size / 2;
  const cy = size / 2 + inset / 2;
  const svgWidth = size;
  const svgHeight = size / 2 + inset + strokeWidth;
  const color =
    [...thresholds].reverse().find((t) => value >= t.value)?.color ?? "#94a3b8";
  const rad = (angle - 180) * (Math.PI / 180);
  const x = cx + r * Math.cos(rad);
  const y = cy + r * Math.sin(rad);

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
      <svg
        width={svgWidth}
        height={svgHeight}
        viewBox={`0 0 ${svgWidth} ${svgHeight}`}
        className="overflow-visible focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        aria-hidden
      >
        {showTrack && (
          <path
            d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`}
            fill="none"
            stroke="#e2e8f0"
            strokeWidth={strokeWidth}
          />
        )}
        <path
          d={`M ${cx - r} ${cy} A ${r} ${r} 0 ${angle > 90 ? 1 : 0} 1 ${x} ${y}`}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
        />
      </svg>
      <p className="-mt-1 text-2xl font-bold text-slate-900 dark:text-white">{value.toFixed(2)}</p>
      <p className="text-sm text-slate-500">{label}</p>
    </div>
  );
}
