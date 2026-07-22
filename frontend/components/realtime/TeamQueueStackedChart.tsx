"use client";

import BklitBarChart from "@/components/charts/bar-chart";
import { Bar } from "@/components/charts/bar";
import { Grid } from "@/components/charts/grid";
import { BarXAxis } from "@/components/charts/bar-x-axis";
import { BarYAxis } from "@/components/charts/bar-y-axis";
import { ChartTooltip } from "@/components/charts/tooltip";
import { GlassCard } from "@/components/ui/GlassCard";
import { COMPACT_CHART_MARGIN } from "@/components/charts/chart-data-utils";

export type TeamQueueRow = {
  team_name: string;
  queued: number;
  bridged: number;
};

type Props = {
  data: TeamQueueRow[];
};

export function TeamQueueStackedChart({ data }: Props) {
  if (data.length === 0) {
    return (
      <GlassCard className="flex h-64 items-center justify-center text-sm text-slate-500">
        No inbound queue activity by team
      </GlassCard>
    );
  }

  return (
    <GlassCard glassSize="sm" className="h-64 p-3 shadow-sm">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Inbound by team — queued vs on call
      </p>
      <div className="h-[calc(100%-1.5rem)] w-full">
        <BklitBarChart
          data={data}
          xDataKey="team_name"
          margin={{ ...COMPACT_CHART_MARGIN, bottom: 48 }}
          stacked
          aspectRatio=""
          className="h-full min-h-0 w-full"
        >
          <Grid horizontal vertical={false} />
          <Bar dataKey="queued" fill="#f59e0b" stroke="#f59e0b" />
          <Bar dataKey="bridged" fill="#1a7ac1" stroke="#1a7ac1" />
          <BarXAxis showAllLabels={false} maxLabels={8} />
          <BarYAxis />
          <ChartTooltip />
        </BklitBarChart>
      </div>
    </GlassCard>
  );
}
