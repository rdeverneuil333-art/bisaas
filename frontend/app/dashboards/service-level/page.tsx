"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  CartesianGrid,
  Line,
  LineChart as ReLineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { GaugeChart } from "@/components/charts/GaugeChart";
import { DashboardShell, KpiTile } from "@/components/dashboards/DashboardShell";
import { useServiceLevelMethod } from "@/hooks/useServiceLevelMethod";
import { ServiceLevelMethodSelect } from "@/components/metrics/ServiceLevelMethodSelect";
import { liveServiceLevel } from "@/lib/serviceLevel";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { apiClient } from "@/services/apiClient";
import {
  formatPercentValue,
  performanceTextClass,
  slaStatusBadge,
  todayRangeIso,
} from "@/lib/dashboardUtils";
import { cn, formatDuration } from "@/lib/utils";

export default function ServiceLevelPage() {
  const liveMetrics = useRealtimeStore((s) => s.liveMetrics);
  const slaBands = useRealtimeStore((s) => s.slaBands);
  const { method: slMethod, option: slOption } = useServiceLevelMethod();
  const slaValue = liveServiceLevel(liveMetrics, "service_level_realtime", slMethod);
  const slaTarget = Number(liveMetrics.realtime_sla_percent ?? 80);
  const slaSeconds = Number(liveMetrics.realtime_sla_seconds ?? 20);
  const shortAbandon = Number(liveMetrics.short_abandoned ?? 0);
  const trueAbandoned = Number(liveMetrics.true_abandoned ?? 0);
  const metCount = slaBands?.met?.count ?? 0;
  const breachedCount = (slaBands?.missed?.count ?? 0) + trueAbandoned;

  const { data: slaTrend = [] } = useQuery({
    queryKey: ["dash-sla-trend", slMethod],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/trend", {
        params: { metric: "sla", interval: "hour", service_level_method: slMethod, ...todayRangeIso() },
      });
      return (data as { timestamp?: string; key?: string; value: number }[]).map((row) => ({
        hour: String(row.timestamp ?? row.key ?? "").slice(11, 16),
        value: Number(row.value ?? 0),
      }));
    },
    refetchInterval: 60_000,
  });

  const { data: queueRows = [] } = useQuery({
    queryKey: ["dash-queues-sla", slMethod],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/queues", {
        params: { ...todayRangeIso(), service_level_method: slMethod },
      });
      return (data as {
        queue_name: string;
        calls_offered: number;
        calls_answered: number;
        service_level: number;
        avg_speed_of_answer: number;
        abandon_rate: number;
      }[]).sort((a, b) => a.service_level - b.service_level);
    },
    refetchInterval: 60_000,
  });

  const gaugeThresholds = useMemo(
    () => [
      { value: 0, color: "#f87171" },
      { value: slaTarget - 10, color: "#fbbf24" },
      { value: slaTarget, color: "#4ade80" },
    ],
    [slaTarget]
  );

  return (
    <DashboardShell
      title="Service Level"
      loginPath="/dashboards/service-level"
      headerExtra={<ServiceLevelMethodSelect compact className="w-72" />}
    >
      <div className="grid h-full min-h-0 gap-2 p-2" style={{ gridTemplateColumns: "35% 65%", gridTemplateRows: "40% 60%" }}>
        <section className="flex flex-col items-center justify-center rounded-lg border border-white/10 bg-white/5 p-3">
          <GaugeChart
            value={slaValue}
            min={0}
            max={100}
            thresholds={gaugeThresholds}
            label="Service Level %"
            size={200}
          />
          <p className="mt-1 text-xs text-slate-400">
            Target: {slaTarget}% in {slaSeconds}s
          </p>
          <p className="text-[10px] text-slate-500" title={slOption.note}>
            {slOption.label}
          </p>
          <p className="text-[10px] text-slate-500">
            Short abandon threshold: {Number(liveMetrics.short_abandon_threshold ?? 10)}s
          </p>
        </section>

        <section className="min-h-0 overflow-hidden rounded-lg border border-white/10 bg-white/5 p-2">
          <h3 className="mb-1 text-xs font-semibold text-white">Service Level — Hourly Today</h3>
          <div className="h-[calc(100%-1.25rem)]">
            <ResponsiveContainer width="100%" height="100%">
              <ReLineChart data={slaTrend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                <XAxis dataKey="hour" tick={{ fontSize: 10, fill: "#94a3b8" }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: "#94a3b8" }} />
                <Tooltip contentStyle={{ background: "#111827", border: "1px solid #334155" }} />
                <ReferenceLine y={slaTarget} stroke="#4ade80" strokeDasharray="4 4" />
                <Line type="monotone" dataKey="value" stroke="#38bdf8" strokeWidth={2} dot={false} />
              </ReLineChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="flex flex-col gap-2 rounded-lg border border-white/10 bg-white/5 p-3">
          <div className="flex flex-1 flex-col justify-center rounded-lg border border-green-500/30 bg-green-500/10 p-3">
            <p className="text-2xl font-bold text-green-400">{metCount.toLocaleString()}</p>
            <p className="text-xs text-slate-400">Met SLA</p>
          </div>
          <div className="flex flex-1 flex-col justify-center rounded-lg border border-amber-500/30 bg-amber-500/10 p-3">
            <p className="text-2xl font-bold text-amber-400">{shortAbandon.toLocaleString()}</p>
            <p className="text-xs text-slate-400">Short Abandoned (excluded)</p>
          </div>
          <div className="flex flex-1 flex-col justify-center rounded-lg border border-red-500/30 bg-red-500/10 p-3">
            <p className="text-2xl font-bold text-red-400">{breachedCount.toLocaleString()}</p>
            <p className="text-xs text-slate-400">Breached SLA</p>
          </div>
          <p className="text-[10px] text-slate-500">
            SL = Met SLA / (Total Offered − Short Abandoned) × 100
          </p>
        </section>

        <section className="min-h-0 overflow-hidden rounded-lg border border-white/10 bg-white/5 p-2">
          <div className="h-full overflow-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-gray-900 text-slate-400">
                <tr>
                  <th className="px-2 py-1 text-left">Queue</th>
                  <th className="px-2 py-1 text-right">Offered</th>
                  <th className="px-2 py-1 text-right">Answered</th>
                  <th className="px-2 py-1 text-right">SLA %</th>
                  <th className="px-2 py-1 text-right">ASA</th>
                  <th className="px-2 py-1 text-right">Abandon</th>
                  <th className="px-2 py-1 text-right">Status</th>
                </tr>
              </thead>
              <tbody>
                {queueRows.map((row) => {
                  const badge = slaStatusBadge(row.service_level, slaTarget);
                  return (
                    <tr
                      key={row.queue_name}
                      className={cn(
                        "border-t border-white/5",
                        row.service_level < slaTarget - 10 && "bg-red-500/10"
                      )}
                    >
                      <td className="px-2 py-1 font-medium text-white">{row.queue_name}</td>
                      <td className="px-2 py-1 text-right">{row.calls_offered}</td>
                      <td className="px-2 py-1 text-right">{row.calls_answered}</td>
                      <td
                        className={cn(
                          "px-2 py-1 text-right font-semibold",
                          performanceTextClass(row.service_level, slaTarget)
                        )}
                      >
                        {formatPercentValue(row.service_level, 0)}
                      </td>
                      <td className="px-2 py-1 text-right">{formatDuration(row.avg_speed_of_answer)}</td>
                      <td className="px-2 py-1 text-right">{formatPercentValue(row.abandon_rate)}</td>
                      <td className="px-2 py-1 text-right">
                        <span className={cn("rounded px-1.5 py-0.5 text-[9px] font-bold", badge.className)}>
                          {badge.label}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </DashboardShell>
  );
}
