"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { GlassCard } from "@/components/ui/GlassCard";
import { useLiveMetricHistory } from "@/hooks/useLiveMetricHistory";
import { formatPercent } from "@/lib/utils";

type Props = {
  metricKey: string;
  title: string;
  subtitle?: string;
  windowSeconds?: number;
  format?: "count" | "percent";
  stroke?: string;
  paused?: boolean;
};

function formatTimeLabel(unixSeconds: number) {
  return new Date(unixSeconds * 1000).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function LiveStreamMetricChart({
  metricKey,
  title,
  subtitle,
  windowSeconds = 120,
  format = "count",
  stroke = "#1a7ac1",
  paused = false,
}: Props) {
  const { history, value } = useLiveMetricHistory(metricKey, { windowSeconds });
  const chartData =
    history.length > 0
      ? history.map((point) => ({
          time: point.time,
          label: formatTimeLabel(point.time),
          value: point.value,
        }))
      : [{ time: Date.now() / 1000, label: "Now", value }];

  return (
    <GlassCard glassSize="sm" className="p-3 shadow-sm">
      <div className="mb-2">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</p>
        {subtitle ? <p className="text-[11px] text-slate-400">{subtitle}</p> : null}
      </div>
      <div className="h-40 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
            <XAxis
              dataKey="label"
              tick={{ fontSize: 10, fill: "#94a3b8" }}
              interval="preserveStartEnd"
              minTickGap={24}
            />
            <YAxis
              tick={{ fontSize: 10, fill: "#94a3b8" }}
              width={32}
              domain={["auto", "auto"]}
              tickFormatter={(v) =>
                format === "percent" ? formatPercent(Number(v), 0) : String(Math.round(Number(v)))
              }
            />
            <Tooltip
              formatter={(v) =>
                format === "percent"
                  ? formatPercent(Number(v), 1)
                  : String(Math.round(Number(v)))
              }
              labelFormatter={(_, payload) =>
                payload?.[0]?.payload?.label ? String(payload[0].payload.label) : ""
              }
            />
            <Line
              type="monotone"
              dataKey="value"
              stroke={stroke}
              strokeWidth={2}
              dot={false}
              isAnimationActive={!paused}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </GlassCard>
  );
}
