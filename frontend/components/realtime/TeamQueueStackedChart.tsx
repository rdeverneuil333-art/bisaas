"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { GlassCard } from "@/components/ui/GlassCard";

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
      <GlassCard className="flex h-64 items-center justify-center p-3 text-sm text-slate-500 shadow-sm">
        No inbound queue activity by team
      </GlassCard>
    );
  }

  return (
    <GlassCard glassSize="sm" className="p-3 shadow-sm">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Inbound by team — waiting vs on call
      </p>
      <div className="h-48 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 24 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
            <XAxis
              dataKey="team_name"
              tick={{ fontSize: 10, fill: "#94a3b8" }}
              interval={0}
              angle={-20}
              textAnchor="end"
              height={48}
            />
            <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} width={32} allowDecimals={false} />
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Bar dataKey="queued" stackId="team" fill="#f59e0b" name="Waiting" />
            <Bar dataKey="bridged" stackId="team" fill="#1a7ac1" name="On call" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </GlassCard>
  );
}
