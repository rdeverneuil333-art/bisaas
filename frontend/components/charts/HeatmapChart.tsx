"use client";

import { useMemo } from "react";
import BklitHeatmapChart from "@/components/charts/heatmap/heatmap-chart";
import { HeatmapCells } from "@/components/charts/heatmap/heatmap-cells";
import { HeatmapYAxis } from "@/components/charts/heatmap/heatmap-y-axis";
import { HeatmapLegend } from "@/components/charts/heatmap/heatmap-legend";
import { HeatmapTooltip } from "@/components/charts/heatmap/heatmap-tooltip";
import { HourHeatmapXAxis } from "@/components/charts/heatmap/hour-heatmap-x-axis";
import {
  buildHourDayHeatmapColorScale,
  buildHourDayHeatmapValueLevel,
  buildThresholdHeatmapColorScale,
  heatmapHourDayTooltipLabel,
  toHourDayHeatmapColumns,
  type HourDayHeatmapPoint,
} from "@/components/charts/heatmap/hour-day-data";
import {
  levelStylesFromColors,
  type HeatmapLevelColors,
} from "@/components/charts/heatmap/heatmap-colors";
import { GlassCard } from "@/components/ui/GlassCard";

export type HeatmapPoint = HourDayHeatmapPoint;

type ColorScaleInput = [string, string, string] | readonly [string, string, string, string, string];

/** Normalize 3- or 5-stop scales into 5 heatmap contribution levels. */
function normalizeLevelColors(scale: ColorScaleInput): HeatmapLevelColors {
  const colors = [...scale] as string[];
  if (colors.length >= 5) {
    return [colors[0]!, colors[1]!, colors[2]!, colors[3]!, colors[4]!];
  }
  return [colors[0]!, colors[0]!, colors[1]!, colors[2]!, colors[2]!];
}

type Props = {
  data: HeatmapPoint[];
  title: string;
  subtitle?: string;
  colorScale: ColorScaleInput;
  /** Fixed value-to-level mapping (e.g. abandon-rate thresholds). Defaults to data-relative scaling. */
  valueLevel?: (count: number) => number;
  height?: number;
  valueSuffix?: string;
  loading?: boolean;
};

export function HeatmapChart({
  data,
  title,
  subtitle,
  colorScale,
  valueLevel: valueLevelProp,
  height = 320,
  valueSuffix = "%",
  loading,
}: Props) {
  const columns = useMemo(() => toHourDayHeatmapColumns(data), [data]);
  const levelColors = useMemo(() => normalizeLevelColors(colorScale), [colorScale]);
  const levelStyles = useMemo(() => levelStylesFromColors(levelColors), [levelColors]);
  const valueLevelFn = useMemo(() => {
    if (valueLevelProp) {
      return (count: number | null | undefined) => valueLevelProp(count ?? 0);
    }
    return buildHourDayHeatmapValueLevel(data);
  }, [valueLevelProp, data]);
  const colorFn = useMemo(() => {
    if (valueLevelProp) {
      return buildThresholdHeatmapColorScale(levelColors, valueLevelProp);
    }
    return buildHourDayHeatmapColorScale(data, levelColors);
  }, [valueLevelProp, data, levelColors]);
  const max = useMemo(() => Math.max(...data.map((point) => point.value), 1), [data]);
  const summaryId = `heatmap-${title.replace(/\s/g, "-")}`;

  return (
    <GlassCard className="overflow-hidden">
      <h3 className="font-semibold">{title}</h3>
      {subtitle ? <p className="text-xs text-slate-500">{subtitle}</p> : null}
      <p id={summaryId} className="sr-only">
        Heatmap of {title}. Values range from 0 to {max.toFixed(1)} across hours and days of week.
      </p>
      <div
        className="relative mt-3 min-h-0 overflow-hidden focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        style={{ height }}
        aria-label={`${title} chart`}
        aria-describedby={summaryId}
        role="img"
        tabIndex={0}
      >
        <BklitHeatmapChart
          data={columns}
          weekStartDay={1}
          layout="fill"
          colorScale={colorFn}
          levelStyles={levelStyles}
          valueLevel={valueLevelFn}
          margin={{ top: 8, right: 12, bottom: 28, left: 36 }}
          gap={2}
          status={loading ? "loading" : "ready"}
          className="h-full min-h-0 w-full"
        >
          <HeatmapCells />
          <HeatmapYAxis tickFilter="all" labelFormat="full" />
          <HourHeatmapXAxis every={3} />
          <HeatmapLegend variant="gradient" />
          <HeatmapTooltip
            formatLabel={(count, date) =>
              heatmapHourDayTooltipLabel(count, date, valueSuffix)
            }
          />
        </BklitHeatmapChart>
      </div>
    </GlassCard>
  );
}
