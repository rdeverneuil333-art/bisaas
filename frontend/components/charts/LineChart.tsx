"use client";

import BklitLineChart from "./line-chart";
import { Line } from "./line";
import { Grid } from "./grid";
import { XAxis } from "./x-axis";
import { YAxis } from "./y-axis";
import { ChartTooltip } from "./tooltip";
import { ChartFrame } from "./ChartFrame";
import { ChartSeriesLegend } from "./ChartSeriesLegend";
import {
  BRAND_CHART_COLORS,
  COMPACT_CHART_MARGIN,
  pivotLineSeries,
  type ChartMargin,
  type LinePoint,
} from "./chart-data-utils";

export type { LinePoint };

type Props = {
  data: LinePoint[];
  title: string;
  subtitle?: string;
  xLabel?: string;
  yLabel?: string;
  height?: number;
  margin?: ChartMargin;
  colors?: string[];
  showLegend?: boolean;
  loading?: boolean;
  hideHeader?: boolean;
  fadeEdges?: boolean;
  animate?: boolean;
  animationDuration?: number;
};

export function LineChart({
  data,
  title,
  subtitle,
  height = 280,
  margin = COMPACT_CHART_MARGIN,
  colors = BRAND_CHART_COLORS,
  showLegend = false,
  loading,
  hideHeader,
  fadeEdges = true,
  animate = true,
  animationDuration = 0,
}: Props) {
  const { rows, seriesKeys } = pivotLineSeries(data);
  const summary = `Line chart showing ${title}. ${data.length} data points across ${
    seriesKeys.length > 1 ? `${seriesKeys.length} series` : "one series"
  }.`;

  return (
    <ChartFrame
      title={title}
      subtitle={subtitle}
      summary={summary}
      height={height}
      hideHeader={hideHeader}
      loading={loading}
      headerExtra={
        showLegend && seriesKeys.length > 1 ? (
          <ChartSeriesLegend seriesKeys={seriesKeys} colors={colors} className="pt-1" />
        ) : undefined
      }
    >
      <BklitLineChart
        data={rows}
        margin={margin}
        status={loading ? "loading" : "ready"}
        aspectRatio=""
        className="h-full min-h-0 w-full"
        animationDuration={animationDuration}
      >
        <Grid horizontal vertical={false} />
        {seriesKeys.map((seriesKey, index) => (
          <Line
            key={seriesKey}
            dataKey={seriesKey}
            stroke={colors[index % colors.length]}
            fadeEdges={fadeEdges}
            animate={animate}
          />
        ))}
        <XAxis />
        <YAxis />
        <ChartTooltip />
      </BklitLineChart>
    </ChartFrame>
  );
}
