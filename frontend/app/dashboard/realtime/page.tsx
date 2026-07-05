"use client";

import { useEffect, useState } from "react";
import { useRealtimeDashboard } from "@/hooks/useRealtimeDashboard";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { useUiStore } from "@/stores/uiStore";
import { KPICard } from "@/components/widgets/KPICard";
import { EmptyState } from "@/components/ui/EmptyState";
import { cn, formatDuration } from "@/lib/utils";
import { Phone } from "lucide-react";

const STATUS_STYLES = {
  connected: "bg-good/20 text-good",
  reconnecting: "bg-warn/20 text-warn",
  offline: "bg-critical/20 text-critical",
};

export default function LiveOperationsPage() {
  useRealtimeDashboard();
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const liveMetrics = useRealtimeStore((s) => s.liveMetrics);
  const connectionStatus = useRealtimeStore((s) => s.connectionStatus);
  const queueStatuses = useRealtimeStore((s) => s.queueStatuses);
  const liveFeed = useRealtimeStore((s) => s.liveFeed);
  const [paused, setPaused] = useState(false);

  useEffect(() => setPageTitle("Live Operations"), [setPageTitle]);

  return (
    <div className="space-y-6" aria-label="Live operations dashboard">
      <div className="flex items-center gap-2">
        <span
          className={cn("rounded-full px-3 py-1 text-xs font-medium capitalize", STATUS_STYLES[connectionStatus])}
          aria-label={`WebSocket connection status: ${connectionStatus}`}
        >
          {connectionStatus}
        </span>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <KPICard title="Calls Today" value={Number(liveMetrics.calls_today ?? 0)} unit="count" />
        <KPICard title="Calls Active Now" value={Number(liveMetrics.calls_active ?? 0)} unit="count" />
        <KPICard title="Abandon Rate Today" value={Number(liveMetrics.abandon_rate_today ?? 0)} unit="percent" />
        <KPICard
          title="Avg Handle Time Today"
          value={Number(liveMetrics.avg_handle_time_today ?? 0)}
          unit="seconds"
        />
        <KPICard title="SLA Today" value={Number(liveMetrics.sla_today ?? 0)} unit="percent" />
        <KPICard title="Agents Available" value={Number(liveMetrics.agents_available ?? 0)} unit="count" />
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {queueStatuses.length === 0 ? (
          <EmptyState title="No live queue data" description="Waiting for WebSocket snapshot from the platform." />
        ) : (
          queueStatuses.map((q) => (
            <div
              key={q.queue_id}
              className="rounded-lg border bg-white p-4 dark:bg-slate-900"
              aria-label={`Live queue status for ${q.queue_name}`}
            >
              <div className="flex items-center gap-2">
                <Phone className="h-4 w-4" aria-hidden />
                <h3 className="font-semibold">{q.queue_name}</h3>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
                <div>
                  <dt className="text-slate-500">Waiting</dt>
                  <dd className="font-medium">{q.waiting}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Longest Wait</dt>
                  <dd>{q.longest_wait_seconds}s</dd>
                </div>
                <div>
                  <dt className="text-slate-500">SLA</dt>
                  <dd
                    className={cn(
                      "font-medium",
                      q.sla_pct >= 80 ? "text-good" : q.sla_pct >= 70 ? "text-warn" : "text-critical"
                    )}
                  >
                    {q.sla_pct}%
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Agents On Call</dt>
                  <dd>{q.agents_on_call}</dd>
                </div>
              </dl>
            </div>
          ))
        )}
      </div>

      <section aria-label="Live interaction feed">
        <h2 className="mb-2 font-semibold">Live Interaction Feed</h2>
        {liveFeed.length === 0 ? (
          <EmptyState title="No live interactions yet" description="New interactions will appear here in real time." />
        ) : (
          <div
            className="max-h-96 overflow-y-auto rounded-lg border focus-visible:ring-2 focus-visible:ring-brand-500"
            onMouseEnter={() => setPaused(true)}
            onMouseLeave={() => setPaused(false)}
            aria-live={paused ? "off" : "polite"}
            aria-label="Live interaction feed table"
            tabIndex={0}
          >
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-slate-50 dark:bg-slate-800">
                <tr>
                  <th className="px-3 py-2 text-left">Time</th>
                  <th className="px-3 py-2 text-left">Agent</th>
                  <th className="px-3 py-2 text-left">Queue</th>
                  <th className="px-3 py-2 text-left">Duration</th>
                  <th className="px-3 py-2 text-left">Status</th>
                </tr>
              </thead>
              <tbody>
                {liveFeed.map((row) => (
                  <tr key={row.id} className="border-t">
                    <td className="px-3 py-2">{row.time}</td>
                    <td className="px-3 py-2">{row.agent_name}</td>
                    <td className="px-3 py-2">{row.queue}</td>
                    <td className="px-3 py-2">{formatDuration(row.duration_seconds)}</td>
                    <td className="px-3 py-2">
                      <span
                        className={cn(
                          "rounded px-2 py-0.5 text-xs",
                          row.status === "Completed"
                            ? "bg-good/20 text-good"
                            : "bg-critical/20 text-critical"
                        )}
                      >
                        {row.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
