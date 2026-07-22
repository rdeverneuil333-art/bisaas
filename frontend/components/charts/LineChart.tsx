"use client";

import BklitLineChart from "./line-chart";
import { Line } from "./line";
import { Grid } from "./grid";
import { XAxis } from "./x-axis";
import { YAxis } from "./y-axis";
import { ChartTooltip } from "./tooltip";
import { ChartFrame } from "./ChartFrame";
import {
  BRAND_CHART_COLORS,
  COMPACT_CHART_MARGIN,
  pivotLineSeries,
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
  colors?: string[];
  showLegend?: boolean;
  loading?: boolean;
  hideHeader?: boolean;
};

export function LineChart({
  data,
  title,
  subtitle,
  height = 280,
  colors = BRAND_CHART_COLORS,
  loading,
  hideHeader,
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
    >
      <BklitLineChart
        data={rows}
        margin={COMPACT_CHART_MARGIN}
        status={loading ? "loading" : "ready"}
        aspectRatio=""
        className="h-full min-h-0 w-full"
      >
        <Grid horizontal vertical={false} />
        {seriesKeys.map((seriesKey, index) => (
          <Line
            key={seriesKey}
            dataKey={seriesKey}
            stroke={colors[index % colors.length]}
          />
        ))}
        <XAxis />
        <YAxis />
        <ChartTooltip />
      </BklitLineChart>
    </ChartFrame>
  );
}
