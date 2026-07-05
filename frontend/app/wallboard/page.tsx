"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useRealtimeDashboard } from "@/hooks/useRealtimeDashboard";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { useAuthStore } from "@/stores/authStore";
import { useTenantStore } from "@/stores/tenantStore";
import { getAccessTokenFromCookie } from "@/lib/authCookies";
import { apiClient } from "@/services/apiClient";
import { KPI_THRESHOLDS } from "@/lib/periodCompare";
import { cn, formatDuration, formatInTenantTimezone, formatPercent } from "@/lib/utils";
import type { KpiThreshold } from "@/components/widgets/KPICard";

function decodeJwtExp(token: string): number | null {
  try {
    const parts = token.split(".");
    if (parts.length < 2) return null;
    const payload = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = payload + "=".repeat((4 - (payload.length % 4)) % 4);
    const json = JSON.parse(atob(padded)) as { exp?: number };
    return typeof json.exp === "number" ? json.exp : null;
  } catch {
    return null;
  }
}

function isTokenValid(token: string | null | undefined): boolean {
  if (!token) return false;
  const exp = decodeJwtExp(token);
  if (exp === null) return true;
  return exp * 1000 > Date.now();
}

function thresholdTextColor(value: number, threshold?: KpiThreshold): string {
  if (!threshold) return "text-white";
  const { good, warn, higherIsBetter = true } = threshold;
  const goodOk = higherIsBetter ? value >= good : value <= good;
  const warnOk = higherIsBetter ? value >= warn : value <= warn;
  if (goodOk) return "text-good";
  if (warnOk) return "text-warn";
  return "text-critical";
}

function formatLongestWait(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return `${m}m ${s}s`;
}

const KPI_ITEMS: {
  key: keyof typeof KPI_THRESHOLDS | null;
  metricKey: string;
  label: string;
  format: (v: number) => string;
}[] = [
  { key: "total_interactions", metricKey: "calls_today", label: "Calls Today", format: (v) => Math.round(v).toLocaleString() },
  { key: null, metricKey: "calls_active", label: "Active Now", format: (v) => Math.round(v).toLocaleString() },
  { key: "abandon_rate", metricKey: "abandon_rate_today", label: "Abandon Rate", format: (v) => formatPercent(v) },
  { key: "avg_handle_time", metricKey: "avg_handle_time_today", label: "Avg Handle Time", format: (v) => formatDuration(v) },
  { key: "service_level", metricKey: "sla_today", label: "SLA Today", format: (v) => formatPercent(v) },
  { key: null, metricKey: "agents_available", label: "Agents Available", format: (v) => Math.round(v).toLocaleString() },
];

const WS_DOT: Record<string, string> = {
  connected: "bg-green-500",
  reconnecting: "bg-amber-500",
  offline: "bg-red-500",
};

function WallboardContent() {
  useRealtimeDashboard();
  const liveMetrics = useRealtimeStore((s) => s.liveMetrics);
  const connectionStatus = useRealtimeStore((s) => s.connectionStatus);
  const queueStatuses = useRealtimeStore((s) => s.queueStatuses);
  const liveFeed = useRealtimeStore((s) => s.liveFeed);
  const tenant = useTenantStore((s) => s.tenant);
  const timezone = tenant?.timezone ?? "UTC";
  const [clock, setClock] = useState(() =>
    formatInTenantTimezone(new Date().toISOString(), timezone, "HH:mm:ss")
  );

  useEffect(() => {
    const id = setInterval(() => {
      setClock(formatInTenantTimezone(new Date().toISOString(), timezone, "HH:mm:ss"));
    }, 1000);
    return () => clearInterval(id);
  }, [timezone]);

  const queueGridClass = useMemo(() => {
    const n = queueStatuses.length;
    if (n <= 1) return "grid-cols-1";
    if (n <= 4) return "grid-cols-2";
    return "grid-cols-3";
  }, [queueStatuses.length]);

  const feedRows = liveFeed.slice(0, 10);

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-gray-950 text-white">
      <style>{`
        @keyframes wallboard-row-in {
          from {
            opacity: 0;
            transform: translateY(-10px);
          }
          to {
            opacity: 1;
            transform: translateY(0);
          }
        }
        .wallboard-feed-row {
          animation: wallboard-row-in 0.45s ease-out;
        }
      `}</style>

      <header className="flex shrink-0 items-center justify-between px-6 py-4">
        <p className="text-sm text-gray-400">{tenant?.name ?? "Contact Centre"}</p>
        <div className="flex items-center gap-3">
          <span
            className={cn("h-2.5 w-2.5 rounded-full", WS_DOT[connectionStatus] ?? WS_DOT.offline)}
            aria-label={`WebSocket ${connectionStatus}`}
            title={`WebSocket ${connectionStatus}`}
          />
          <time className="font-mono text-lg tabular-nums text-white">{clock}</time>
        </div>
      </header>

      <section
        className="mx-6 shrink-0 rounded-lg border border-gray-800 bg-gray-900 px-4 py-5"
        aria-label="Live KPI ticker"
      >
        <div className="grid grid-cols-2 gap-6 md:grid-cols-3 xl:grid-cols-6">
          {KPI_ITEMS.map(({ key, metricKey, label, format }) => {
            const value = Number(liveMetrics[metricKey] ?? 0);
            const threshold = key ? KPI_THRESHOLDS[key] : undefined;
            return (
              <div key={metricKey} className="text-center md:text-left">
                <p className="text-xs uppercase tracking-wide text-gray-500">{label}</p>
                <p className={cn("mt-1 text-3xl font-semibold tabular-nums", thresholdTextColor(value, threshold))}>
                  {format(value)}
                </p>
              </div>
            );
          })}
        </div>
      </section>

      <section className="min-h-0 flex-1 overflow-auto px-6 py-4" aria-label="Queue status">
        {queueStatuses.length === 0 ? (
          <p className="text-center text-sm text-gray-500">Waiting for live queue data…</p>
        ) : (
          <div className={cn("grid gap-4", queueGridClass)}>
            {queueStatuses.map((q) => (
              <div
                key={q.queue_id}
                className="rounded-lg border border-gray-800 bg-gray-900 p-4"
                aria-label={`Queue ${q.queue_name}`}
              >
                <h3 className="text-lg font-bold text-white">{q.queue_name}</h3>
                <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                  <div>
                    <dt className="text-gray-500">Waiting</dt>
                    <dd className="font-semibold text-white">{q.waiting}</dd>
                  </div>
                  <div>
                    <dt className="text-gray-500">Longest Wait</dt>
                    <dd className="text-white">{formatLongestWait(q.longest_wait_seconds)}</dd>
                  </div>
                  <div>
                    <dt className="text-gray-500">SLA</dt>
                    <dd
                      className={cn(
                        "font-semibold",
                        q.sla_pct >= 80 ? "text-good" : q.sla_pct >= 70 ? "text-warn" : "text-critical"
                      )}
                    >
                      {formatPercent(q.sla_pct, 0)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-gray-500">Agents on Call</dt>
                    <dd className="text-white">{q.agents_on_call}</dd>
                  </div>
                </dl>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="shrink-0 border-t border-gray-800 px-6 py-4" aria-label="Recent interactions">
        <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-400">Recent Interactions</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-500">
                <th className="pb-2 pr-4 font-medium">Time</th>
                <th className="pb-2 pr-4 font-medium">Agent</th>
                <th className="pb-2 pr-4 font-medium">Queue</th>
                <th className="pb-2 pr-4 font-medium">Duration</th>
                <th className="pb-2 font-medium">Outcome</th>
              </tr>
            </thead>
            <tbody>
              {feedRows.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-4 text-center text-gray-500">
                    No recent interactions
                  </td>
                </tr>
              ) : (
                feedRows.map((row) => (
                  <tr key={row.id} className="wallboard-feed-row border-t border-gray-800">
                    <td className="py-2 pr-4 text-gray-300">{row.time}</td>
                    <td className="py-2 pr-4 text-white">{row.agent_name}</td>
                    <td className="py-2 pr-4 text-gray-300">{row.queue}</td>
                    <td className="py-2 pr-4 text-gray-300">{formatDuration(row.duration_seconds)}</td>
                    <td className="py-2">
                      <span
                        className={cn(
                          "font-medium",
                          row.status === "Completed" ? "text-good" : "text-critical"
                        )}
                      >
                        {row.status}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export default function WallboardPage() {
  const router = useRouter();
  const setTenant = useTenantStore((s) => s.setTenant);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const token = getAccessTokenFromCookie();
    if (!isTokenValid(token)) {
      router.replace("/login?next=/wallboard");
      return;
    }

    if (token && useAuthStore.getState().accessToken !== token) {
      useAuthStore.setState({ accessToken: token });
    }

    void (async () => {
      try {
        const { data } = await apiClient.get("/auth/me");
        if (data.tenant?.name || data.user?.tenant_id) {
          setTenant({
            tenant_id: data.user.tenant_id,
            name: data.tenant?.name ?? "Contact Centre",
            timezone: data.tenant?.timezone ?? "UTC",
          });
        }
        setReady(true);
      } catch {
        router.replace("/login?next=/wallboard");
      }
    })();
  }, [router, setTenant]);

  if (!ready) {
    return (
      <div className="flex h-screen w-screen items-center justify-center bg-gray-950 text-gray-400">
        Loading wallboard…
      </div>
    );
  }

  return <WallboardContent />;
}
