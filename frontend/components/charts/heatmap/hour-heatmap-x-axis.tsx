"use client";

import { memo, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { cn } from "@/lib/utils";
import { useHeatmap } from "./heatmap-context";

export interface HourHeatmapXAxisProps {
  className?: string;
  /** Show a label every N hours. Default: 3 */
  every?: number;
}

export const HourHeatmapXAxis = memo(function HourHeatmapXAxis({
  className,
  every = 3,
}: HourHeatmapXAxisProps) {
  const { containerRef, data, margin, xScale, binWidth, gap } = useHeatmap();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const labels = useMemo(() => {
    const ticks: { label: string; x: number; key: string }[] = [];
    for (let columnIndex = 0; columnIndex < data.length; columnIndex++) {
      if (columnIndex % every !== 0 && columnIndex !== data.length - 1) {
        continue;
      }
      ticks.push({
        label: `${String(columnIndex).padStart(2, "0")}:00`,
        x: margin.left + xScale(columnIndex) + (binWidth - gap) / 2,
        key: `hour-${columnIndex}`,
      });
    }
    return ticks;
  }, [binWidth, data.length, every, gap, margin.left, xScale]);

  const container = containerRef.current;
  if (!(mounted && container)) {
    return null;
  }

  return createPortal(
    labels.map((tick) => (
      <div
        className="pointer-events-none absolute"
        key={tick.key}
        style={{
          bottom: 4,
          left: tick.x,
          width: 0,
          display: "flex",
          justifyContent: "center",
          transform: "translateX(-50%)",
        }}
      >
        <span className={cn("whitespace-nowrap text-chart-label text-[10px]", className)}>
          {tick.label}
        </span>
      </div>
    )),
    container
  );
});

HourHeatmapXAxis.displayName = "HourHeatmapXAxis";

export default HourHeatmapXAxis;
