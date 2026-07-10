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
      <div className="flex h-64 items-center justify-center rounded-xl border bg-white text-sm text-slate-500 dark:bg-slate-900">
        No inbound queue activity by team
      </div>
    );
  }

  return (
    <div className="h-64 rounded-xl border bg-white p-3 shadow-sm dark:bg-slate-900">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Inbound by team — queued vs on call
      </p>
      <ResponsiveContainer width="100%" height="90%">
        <BarChart data={data} margin={{ top: 4, right: 8, left: 0, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis dataKey="team_name" tick={{ fontSize: 11 }} interval={0} angle={-12} textAnchor="end" height={50} />
          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={32} />
          <Tooltip />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="queued" name="Queued" stackId="a" fill="#f59e0b" radius={[0, 0, 0, 0]} />
          <Bar dataKey="bridged" name="On Call" stackId="a" fill="#2563eb" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
