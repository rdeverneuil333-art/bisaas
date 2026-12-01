"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { LineChart } from "@/components/charts/LineChart";
import { BarChart } from "@/components/charts/BarChart";
import { DashboardShell, KpiTile } from "@/components/dashboards/DashboardShell";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { apiClient } from "@/services/apiClient";
import { CHART_COLORS, formatWait, tenantHour, todayRangeIso } from "@/lib/dashboardUtils";
import { cn } from "@/lib/utils";

function current30MinBucket(): { label: string; start: Date; end: Date } {
  const now = new Date();
  const start = new Date(now);
  start.setMinutes(now.getMinutes() < 30 ? 0 : 30, 0, 0);
  const end = new Date(start);
  end.setMinutes(start.getMinutes() + 30);
  return {
    label: `${start.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} – ${end.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`,
    start,
    end,
  };
}

function capacityAdvice(ratio: number): { text: string; color: string } {
  if (ratio < 1) return { text: "Capacity adequate — consider breaks", color: "text-green-400" };
  if (ratio < 1.5) return { text: "Normal load — monitor", color: "text-white" };
  if (ratio < 2.5) return { text: "High load — hold breaks", color: "text-amber-400" };
  return { text: "Critical — escalate to WFM", color: "text-red-400" };
}

export default function VolumeCapacityPage() {
  const liveMetrics = useRealtimeStore((s) => s.liveMetrics);
  const queueStatuses = useRealtimeStore((s) => s.queueStatuses);
  const hourlyVolume = useRealtimeStore((s) => s.hourlyVolume);
  const range = todayRangeIso();
  const interval = current30MinBucket();

  const waiting = queueStatuses.reduce((s, q) => s + q.waiting, 0);
  const agentsAvailable = Number(liveMetrics.agents_available ?? 0);
  // Hourly live buckets are tenant-local hours, so index them with the tenant's clock.
  const hourNow = tenantHour();
  const callsThisHour = hourlyVolume[hourNow]?.count ?? 0;
  const totalToday = Number(liveMetrics.calls_offered ?? 0);
  const hoursElapsed = Math.max(hourNow + 1, 1);
  const avgPerHour = totalToday / hoursElapsed;

  const peakHour = useMemo(() => {
    let best = hourlyVolume[0];
    for (const row of hourlyVolume) {
      if ((row?.count ?? 0) > (best?.count ?? 0)) best = row;
    }
    return best;
  }, [hourlyVolume]);

  const busiestQueue = useMemo(() => {
    if (queueStatuses.length === 0) return "—";
    return [...queueStatuses].sort((a, b) => b.waiting - a.waiting)[0]?.queue_name ?? "—";
  }, [queueStatuses]);

  const { data: intervalVolume = [] } = useQuery({
    queryKey: ["dash-volume-30min"],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/trend", {
        params: {
          metric: "volume",
          interval: "30min",
          group_by: "queue",
          ...range,
        },
      });
      return (data as { timestamp?: string; key?: string; value: number; series?: string }[]).map(
        (row) => ({
          label: new Date(String(row.timestamp ?? row.key)).toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          }),
          value: Number(row.value ?? 0),
          series: row.series ?? "Queue",
          timestamp: String(row.timestamp ?? row.key ?? ""),
        })
      );
    },
    refetchInterval: 60_000,
  });

  const { data: todayHourly = [] } = useQuery({
    queryKey: ["dash-volume-hour-today"],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/trend", {
        params: { metric: "volume", interval: "hour", ...range },
      });
      return (data as { timestamp?: string; key?: string; value: number }[]).map((row) => ({
        timestamp: String(row.timestamp ?? row.key ?? ""),
        value: Number(row.value ?? 0),
        series: "Today",
      }));
    },
    refetchInterval: 60_000,
  });

  const { data: typicalHourly = [] } = useQuery({
    queryKey: ["dash-volume-typical"],
    queryFn: async () => {
      const end = new Date();
      end.setHours(0, 0, 0, 0);
      const start = new Date(end);
      start.setDate(start.getDate() - 28);
      const { data } = await apiClient.get("/metrics/trend", {
        params: {
          metric: "volume",
          interval: "hour",
          date_from: start.toISOString(),
          date_to: end.toISOString(),
        },
      });
      const dow = new Date().getDay();
      const buckets = new Map<number, number[]>();
      (data as { timestamp?: string; key?: string; value: number }[]).forEach((row) => {
        const ts = new Date(String(row.timestamp ?? row.key));
        if (ts.getDay() !== dow) return;
        const hour = ts.getHours();
        const list = buckets.get(hour) ?? [];
        list.push(Number(row.value ?? 0));
        buckets.set(hour, list);
      });
      return [...buckets.entries()].map(([hour, vals]) => ({
        timestamp: `${String(hour).padStart(2, "0")}:00`,
        value: vals.reduce((a, b) => a + b, 0) / vals.length,
        series: "Typical",
      }));
    },
    refetchInterval: 60_000,
  });

  const callsThisInterval = useMemo(() => {
    const now = Date.now();
    const startMs = interval.start.getTime();
    const endMs = interval.end.getTime();
    return intervalVolume
      .filter((row) => {
        const t = new Date(row.timestamp).getTime();
        return t >= startMs && t < endMs;
      })
      .reduce((s, row) => s + row.value, 0);
  }, [intervalVolume, interval]);

  const ratio = agentsAvailable > 0 ? (waiting + callsThisInterval) / agentsAvailable : 0;
  const advice = capacityAdvice(ratio);

  const todayTotal = todayHourly.reduce((s, r) => s + r.value, 0);
  const typicalTotal = typicalHourly.reduce((s, r) => s + r.value, 0);
  const aboveTypical = todayTotal > typicalTotal * 1.05;

  return (
    <DashboardShell title="Volume and Capacity" loginPath="/dashboards/volume-capacity">
      <div className="grid h-full min-h-0 grid-rows-[20%_50%_30%] gap-2 p-2">
        <section className="grid grid-cols-5 gap-2">
          <KpiTile label="Calls This Hour" value={String(callsThisHour)} />
          <KpiTile label="Calls This 30-Min" value={String(Math.round(callsThisInterval))} />
          <KpiTile label="Avg Calls / Hour Today" value={Math.round(avgPerHour).toLocaleString()} />
          <KpiTile
            label="Peak Hour Today"
            value={peakHour ? `${peakHour.label} (${peakHour.count})` : "—"}
          />
          <KpiTile label="Busiest Queue Now" value={busiestQueue} />
        </section>

        <section className="min-h-0 overflow-hidden rounded-lg border border-white/10 bg-white/5 p-2">
          <h3 className="mb-1 text-xs font-semibold text-white">
            Interaction Volume by 30-Min Interval — Today
          </h3>
          <BarChart
            title=""
            data={intervalVolume}
            stacked
            height={280}
            colors={CHART_COLORS}
            hideHeader
          />
        </section>

        <section className="grid min-h-0 grid-cols-2 gap-2">
          <div className="rounded-lg border border-white/10 bg-white/5 p-3">
            <h3 className="text-xs font-semibold text-white">Current Interval: {interval.label}</h3>
            <div className="mt-2 grid grid-cols-2 gap-2 text-sm">
              <div>
                <p className="text-slate-500">Calls This Interval</p>
                <p className="text-xl font-bold text-white">{Math.round(callsThisInterval)}</p>
              </div>
              <div>
                <p className="text-slate-500">Agents Available</p>
                <p className="text-xl font-bold text-green-400">{agentsAvailable}</p>
              </div>
              <div>
                <p className="text-slate-500">Calls Waiting</p>
                <p className="text-xl font-bold text-amber-400">{waiting}</p>
              </div>
              <div>
                <p className="text-slate-500">Avg Wait Time</p>
                <p className="text-xl font-bold text-white">
                  {formatWait(
                    queueStatuses.length
                      ? Math.max(...queueStatuses.map((q) => q.longest_wait_seconds))
                      : 0
                  )}
                </p>
              </div>
            </div>
            <p className="mt-3 text-sm text-slate-300">
              Calls per available agent:{" "}
              <span
                className={cn(
                  "font-bold",
                  ratio < 1.5 ? "text-green-400" : ratio < 2.5 ? "text-amber-400" : "text-red-400"
                )}
              >
                {ratio.toFixed(2)}
              </span>
            </p>
            <p className={cn("mt-1 text-xs", advice.color)}>{advice.text}</p>
          </div>

          <div className="relative min-h-0 overflow-hidden rounded-lg border border-white/10 bg-white/5 p-2">
            <h3 className="text-xs font-semibold text-white">
              Today vs Typical {new Date().toLocaleDateString(undefined, { weekday: "long" })}
            </h3>
            {aboveTypical && (
              <span className="absolute right-2 top-2 rounded bg-amber-500/20 px-2 py-0.5 text-[10px] font-bold text-amber-400">
                Above typical volume
              </span>
            )}
            <LineChart
              title=""
              data={[...todayHourly, ...typicalHourly].map((d) => ({
                timestamp: d.timestamp.slice(11, 16) || d.timestamp,
                value: d.value,
                series: d.series,
              }))}
              height={180}
              colors={["#38bdf8", "#94a3b8"]}
              hideHeader
            />
          </div>
        </section>
      </div>
    </DashboardShell>
  );
}
