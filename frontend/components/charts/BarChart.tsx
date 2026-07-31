"use client";

import BklitBarChart from "./bar-chart";
import { Bar } from "./bar";
import { Grid } from "./grid";
import { BarXAxis } from "./bar-x-axis";
import { BarYAxis } from "./bar-y-axis";
import { ChartTooltip } from "./tooltip";
import { ChartFrame } from "./ChartFrame";
import { ChartSeriesLegend } from "./ChartSeriesLegend";
import {
  BRAND_CHART_COLORS,
  COMPACT_CHART_MARGIN,
  toBarChartRows,
  type BarPoint,
  type ChartMargin,
} from "./chart-data-utils";

export type { BarPoint };

type Props = {
  data: BarPoint[];
  title: string;
  subtitle?: string;
  horizontal?: boolean;
  stacked?: boolean;
  colors?: string[];
  height?: number;
  margin?: ChartMargin;
  loading?: boolean;
  showPercentLabels?: boolean;
  showLegend?: boolean;
  hideHeader?: boolean;
  maxLabels?: number;
};

export function BarChart({
  data,
  title,
  subtitle,
  horizontal,
  stacked,
  colors = BRAND_CHART_COLORS,
  height = 280,
  margin = COMPACT_CHART_MARGIN,
  loading,
  hideHeader,
  showLegend = false,
  maxLabels,
}: Props) {
  const { rows, seriesKeys, multiSeries } = toBarChartRows(data);
  const summary = multiSeries
    ? `${title}: stacked bar chart with ${seriesKeys.length} series across ${rows.length} categories.`
    : `${title}: bar chart showing ${rows.length} categories.`;
  const isHorizontal = Boolean(horizontal);

  return (
    <ChartFrame
      title={title}
      subtitle={subtitle}
      summary={summary}
      height={height}
      hideHeader={hideHeader}
      loading={loading}
      headerExtra={
        showLegend && multiSeries ? (
          <ChartSeriesLegend seriesKeys={seriesKeys} colors={colors} className="pt-1" />
        ) : undefined
      }
    >
      <BklitBarChart
        data={rows}
        xDataKey="label"
        margin={margin}
        orientation={isHorizontal ? "horizontal" : "vertical"}
        stacked={Boolean(stacked && multiSeries)}
        status={loading ? "loading" : "ready"}
        aspectRatio=""
        className="h-full min-h-0 w-full"
      >
        <Grid horizontal vertical={false} />
        {multiSeries ? (
          seriesKeys.map((seriesKey, index) => (
            <Bar
              key={seriesKey}
              dataKey={seriesKey}
              fill={colors[index % colors.length]}
              stroke={colors[index % colors.length]}
            />
          ))
        ) : (
          <Bar dataKey="value" fill={colors[0]} stroke={colors[0]} />
        )}
        {isHorizontal ? (
          <BarYAxis showAllLabels labelMaxWidth={margin.left - 12} />
        ) : (
          <BarXAxis
            showAllLabels={maxLabels == null}
            maxLabels={maxLabels ?? 24}
          />
        )}
        <ChartTooltip />
      </BklitBarChart>
    </ChartFrame>
  );
}
