"use client";

import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { GlassCard } from "@/components/ui/GlassCard";

export type HoursBreakdown = {
  business_hours: number;
  outside_hours: number;
  weekend: number;
  business_hours_pct: number;
  outside_hours_pct: number;
  weekend_pct: number;
  business_hours_start: number;
  business_hours_end: number;
};

const COLORS = ["#2563eb", "#d97706", "#64748b"];

type Props = {
  data: HoursBreakdown;
};

export function HoursBreakdownPanel({ data }: Props) {
  const chartData = [
    { name: "Business hours", value: data.business_hours, pct: data.business_hours_pct },
    { name: "Outside hours", value: data.outside_hours, pct: data.outside_hours_pct },
    { name: "Weekend", value: data.weekend, pct: data.weekend_pct },
  ].filter((d) => d.value > 0);

  const total = data.business_hours + data.outside_hours + data.weekend;

  return (
    <GlassCard glassSize="sm" className="p-3 shadow-sm">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">When calls arrive</p>
      <p className="mt-0.5 text-[10px] text-slate-400">
        Business {data.business_hours_start}:00–{data.business_hours_end}:00 (tenant local)
      </p>
      <div className="mt-2 flex items-center gap-4">
        <div className="h-40 w-40 shrink-0">
          {total > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={chartData} dataKey="value" innerRadius={36} outerRadius={58} paddingAngle={2}>
                  {chartData.map((_, i) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex h-full items-center justify-center text-xs text-slate-400">No data</div>
          )}
        </div>
        <ul className="flex-1 space-y-2 text-sm">
          {chartData.map((row, i) => (
            <li key={row.name} className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: COLORS[i] }} />
                {row.name}
              </span>
              <span className="font-medium">
                {row.pct}% <span className="text-slate-400">({row.value})</span>
              </span>
            </li>
          ))}
        </ul>
      </div>
    </GlassCard>
  );
}
