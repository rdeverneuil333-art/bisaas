"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { GlassCard } from "@/components/ui/GlassCard";

export type HourlyVolumePoint = {
  hour: number;
  label: string;
  count: number;
};

type Props = {
  data: HourlyVolumePoint[];
};

export function HourlyVolumeChart({ data }: Props) {
  const total = data.reduce((sum, point) => sum + point.count, 0);

  return (
    <GlassCard glassSize="sm" className="p-3 shadow-sm">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Hourly volume today
      </p>
      <div className="h-40 w-full">
        {total > 0 ? (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
              <XAxis dataKey="label" tick={{ fontSize: 10, fill: "#94a3b8" }} interval="preserveStartEnd" />
              <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} width={32} allowDecimals={false} />
              <Tooltip />
              <Area
                type="monotone"
                dataKey="count"
                stroke="#1a7ac1"
                fill="#4ebdef"
                fillOpacity={0.35}
                strokeWidth={2}
              />
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <div className="flex h-full items-center justify-center text-xs text-slate-400">
            No calls recorded yet today
          </div>
        )}
      </div>
    </GlassCard>
  );
}
