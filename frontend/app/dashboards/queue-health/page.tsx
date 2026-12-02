"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Mail, MessageSquare, Phone } from "lucide-react";
import { LineChart } from "@/components/charts/LineChart";
import { DashboardShell, KpiTile } from "@/components/dashboards/DashboardShell";
import { useServiceLevelMethod } from "@/hooks/useServiceLevelMethod";
import { ServiceLevelMethodSelect } from "@/components/metrics/ServiceLevelMethodSelect";
import { liveServiceLevel, rowServiceLevel } from "@/lib/serviceLevel";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { apiClient } from "@/services/apiClient";
import {
  CHART_COLORS,
  formatPercentValue,
  formatWait,
  performanceTextClass,
  slaBorderClass,
  todayRangeIso,
} from "@/lib/dashboardUtils";
import { cn } from "@/lib/utils";

function channelIcon(channel: string) {
  if (channel === "chat") return MessageSquare;
  if (channel === "email") return Mail;
  return Phone;
}

export default function QueueHealthPage() {
  const liveMetrics = useRealtimeStore((s) => s.liveMetrics);
  const queueStatuses = useRealtimeStore((s) => s.queueStatuses);
  const { method: slMethod } = useServiceLevelMethod();
  const serviceLevel = liveServiceLevel(liveMetrics, "service_level_realtime", slMethod);
  const slaTarget = Number(liveMetrics.realtime_sla_percent ?? 80);
  const slaSeconds = Number(liveMetrics.realtime_sla_seconds ?? 20);
  const range = todayRangeIso();

  const waitingNow = useMemo(
    () => queueStatuses.reduce((sum, q) => sum + q.waiting, 0),
    [queueStatuses]
  );

  const longestWait = useMemo(() => {
    if (queueStatuses.length === 0) return 0;
    return Math.max(...queueStatuses.map((q) => q.longest_wait_seconds));
  }, [queueStatuses]);

  const { data: abandonTrend = [] } = useQuery({
    queryKey: ["dash-abandon-trend", queueStatuses.map((q) => q.queue_id).join(",")],
    queryFn: async () => {
      const queues = queueStatuses.slice(0, 8);
      if (queues.length === 0) {
        const { data } = await apiClient.get("/metrics/trend", {
          params: { metric: "abandon_rate", interval: "hour", ...range },
        });
        return (data as { timestamp?: string; key?: string; value: number }[]).map((row) => ({
          timestamp: String(row.timestamp ?? row.key ?? ""),
          value: Number(row.value ?? 0),
          series: "All Queues",
        }));
      }
      const results = await Promise.all(
        queues.map(async (q) => {
          const { data } = await apiClient.get("/metrics/trend", {
            params: {
              metric: "abandon_rate",
              interval: "hour",
              ...range,
              queue_ids: [q.queue_id],
            },
          });
          return (data as { timestamp?: string; key?: string; value: number }[]).map((row) => ({
            timestamp: String(row.timestamp ?? row.key ?? ""),
            value: Number(row.value ?? 0),
            series: q.queue_name,
          }));
        })
      );
      return results.flat();
    },
    refetchInterval: 60_000,
    enabled: queueStatuses.length >= 0,
  });

  return (
    <DashboardShell
      title="Queue Health Monitor"
      loginPath="/dashboards/queue-health"
      headerExtra={<ServiceLevelMethodSelect compact className="w-72" />}
    >
      <div className="grid h-full min-h-0 grid-rows-[25%_50%_25%] gap-2 p-2">
        <section className="grid grid-cols-5 gap-2">
          <KpiTile
            label="Total Calls Today"
            value={Math.round(Number(liveMetrics.calls_offered ?? 0)).toLocaleString()}
            metricKey="calls_offered"
          />
          <KpiTile
            label="Calls Waiting Now"
            value={String(waitingNow)}
            metricKey="queued_now"
            valueClassName={waitingNow > 5 ? "text-amber-400" : "text-green-400"}
          />
          <KpiTile
            label="True Abandon Rate"
            value={formatPercentValue(Number(liveMetrics.true_abandon_rate ?? 0))}
            metricKey="true_abandon_rate"
            valueClassName={performanceTextClass(
              Number(liveMetrics.true_abandon_rate ?? 0),
              10,
              false
            )}
          />
          <KpiTile
            label="Service Level Today"
            value={formatPercentValue(serviceLevel, 0)}
            metricKey="service_level_realtime"
            valueClassName={performanceTextClass(
              serviceLevel,
              slaTarget
            )}
          />
          <KpiTile
            label="Longest Wait Now"
            value={formatWait(longestWait)}
            valueClassName={
              longestWait > slaSeconds * 3 ? "text-red-400" : longestWait > slaSeconds ? "text-amber-400" : "text-green-400"
            }
          />
        </section>

        <section className="min-h-0 overflow-hidden rounded-lg border border-white/10 bg-white/5 p-2">
          <div
            className={cn(
              "grid h-full gap-2",
              queueStatuses.length <= 2
                ? "grid-cols-2"
                : queueStatuses.length <= 4
                  ? "grid-cols-2 lg:grid-cols-4"
                  : "grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
            )}
          >
            {queueStatuses.map((q) => {
              const qSla = rowServiceLevel(q, "sla_pct", slMethod);
              const Icon = channelIcon(q.channel);
              const critical =
                qSla < slaTarget - 10 || q.longest_wait_seconds > slaSeconds * 3;
              const barPct = Math.min(100, Math.max(0, qSla));
              const barColor =
                qSla >= slaTarget
                  ? "bg-green-400"
                  : qSla >= slaTarget - 5
                    ? "bg-amber-400"
                    : "bg-red-400";
              return (
                <div
                  key={q.queue_id}
                  className={cn(
                    "relative flex flex-col rounded-lg border bg-gray-900/60 p-3",
                    slaBorderClass(qSla, slaTarget)
                  )}
                >
                  {critical && (
                    <span className="absolute right-2 top-2 rounded bg-red-500/20 px-1.5 py-0.5 text-[9px] font-bold text-red-400">
                      CRITICAL
                    </span>
                  )}
                  <div className="flex items-center gap-2">
                    <Icon className="h-4 w-4 text-sky-400" />
                    <h3 className="truncate font-semibold text-white">{q.queue_name}</h3>
                  </div>
                  <div className="mt-2 grid grid-cols-3 gap-1 text-xs">
                    <div>
                      <p className="text-slate-500">Waiting</p>
                      <p className="font-semibold text-white">{q.waiting}</p>
                    </div>
                    <div>
                      <p className="text-slate-500">Longest</p>
                      <p className="font-semibold">{formatWait(q.longest_wait_seconds)}</p>
                    </div>
                    <div>
                      <p className="text-slate-500">On Call</p>
                      <p className="font-semibold text-white">{q.agents_on_call}</p>
                    </div>
                  </div>
                  <div className="mt-2 grid grid-cols-3 gap-1 text-xs">
                    <div>
                      <p className="text-slate-500">SLA</p>
                      <p
                        className={cn(
                          "font-semibold",
                          performanceTextClass(qSla, slaTarget)
                        )}
                      >
                        {formatPercentValue(qSla, 0)}
                      </p>
                    </div>
                    <div>
                      <p className="text-slate-500">Today</p>
                      <p className="font-semibold text-white">—</p>
                    </div>
                    <div>
                      <p className="text-slate-500">Abandon</p>
                      <p className="font-semibold text-amber-400">—</p>
                    </div>
                  </div>
                  <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10">
                    <div className={cn("h-full rounded-full", barColor)} style={{ width: `${barPct}%` }} />
                  </div>
                </div>
              );
            })}
            {queueStatuses.length === 0 && (
              <p className="col-span-full flex items-center justify-center text-sm text-slate-500">
                Waiting for live queue data…
              </p>
            )}
          </div>
        </section>

        <section className="min-h-0 overflow-hidden rounded-lg border border-white/10 bg-white/5 p-2">
          <LineChart
            title="Abandon Rate by Queue — Today"
            data={abandonTrend.map((d) => ({
              timestamp: d.timestamp.slice(11, 16) || d.timestamp,
              value: d.value,
              series: d.series,
            }))}
            height={160}
            colors={CHART_COLORS}
            hideHeader
          />
          <p className="text-center text-[10px] text-slate-500">
            Target abandon threshold: 10% (dashed reference)
          </p>
        </section>
      </div>
    </DashboardShell>
  );
}
