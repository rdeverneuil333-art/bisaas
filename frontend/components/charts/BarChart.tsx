"use client";

import BklitBarChart from "./bar-chart";
import { Bar } from "./bar";
import { Grid } from "./grid";
import { BarXAxis } from "./bar-x-axis";
import { BarYAxis } from "./bar-y-axis";
import { ChartTooltip } from "./tooltip";
import { ChartFrame } from "./ChartFrame";
import {
  BRAND_CHART_COLORS,
  COMPACT_CHART_MARGIN,
  toBarChartRows,
  type BarPoint,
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
  loading?: boolean;
  showPercentLabels?: boolean;
  hideHeader?: boolean;
};

export function BarChart({
  data,
  title,
  subtitle,
  horizontal,
  stacked,
  colors = BRAND_CHART_COLORS,
  height = 280,
  loading,
  hideHeader,
}: Props) {
  const { rows, seriesKeys, multiSeries } = toBarChartRows(data);
  const summary = multiSeries
    ? `${title}: stacked bar chart with ${seriesKeys.length} series across ${data.length} data points.`
    : `${title}: bar chart showing ${data.length} categories.`;

  return (
    <ChartFrame
      title={title}
      subtitle={subtitle}
      summary={summary}
      height={height}
      hideHeader={hideHeader}
      loading={loading}
    >
      <BklitBarChart
        data={rows}
        xDataKey="label"
        margin={COMPACT_CHART_MARGIN}
        orientation={horizontal ? "horizontal" : "vertical"}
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
        <BarXAxis />
        <BarYAxis />
        <ChartTooltip />
      </BklitBarChart>
    </ChartFrame>
  );
}
