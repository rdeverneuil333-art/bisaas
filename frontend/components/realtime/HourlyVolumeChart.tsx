"use client";

import BklitAreaChart from "@/components/charts/area-chart";
import { Area } from "@/components/charts/area";
import { Grid } from "@/components/charts/grid";
import { XAxis } from "@/components/charts/x-axis";
import { YAxis } from "@/components/charts/y-axis";
import { ChartTooltip } from "@/components/charts/tooltip";
import { GlassCard } from "@/components/ui/GlassCard";
import { COMPACT_CHART_MARGIN } from "@/components/charts/chart-data-utils";

export type HourlyVolumePoint = {
  hour: number;
  label: string;
  count: number;
};

type Props = {
  data: HourlyVolumePoint[];
};

export function HourlyVolumeChart({ data }: Props) {
  const rows = data.map((point) => {
    const date = new Date();
    date.setHours(point.hour, 0, 0, 0);
    return { date, count: point.count, label: point.label };
  });

  return (
    <GlassCard glassSize="sm" className="h-56 p-3 shadow-sm">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Hourly volume today
      </p>
      <div className="h-[calc(100%-1.5rem)] w-full">
        <BklitAreaChart
          data={rows}
          margin={{ ...COMPACT_CHART_MARGIN, top: 12, left: 28 }}
          aspectRatio=""
          className="h-full min-h-0 w-full"
        >
          <Grid horizontal vertical={false} />
          <Area dataKey="count" fill="var(--chart-line-primary)" stroke="var(--chart-line-primary)" />
          <XAxis numTicks={6} />
          <YAxis numTicks={4} formatLargeNumbers={false} />
          <ChartTooltip />
        </BklitAreaChart>
      </div>
    </GlassCard>
  );
}
