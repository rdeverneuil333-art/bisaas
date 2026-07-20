"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Activity, Radio, Users } from "lucide-react";
import { useRealtimeDashboard } from "@/hooks/useRealtimeDashboard";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { useAuthStore } from "@/stores/authStore";
import { useTenantStore } from "@/stores/tenantStore";
import { getAccessTokenFromCookie } from "@/lib/authCookies";
import { apiClient } from "@/services/apiClient";
import { ConfigureThresholdsButton } from "@/components/realtime/ConfigureThresholdsButton";
import { RealtimeThresholdProvider, useRealtimeThresholds } from "@/components/realtime/RealtimeThresholdProvider";
import { resolveMetricTierColor, tierValueClass } from "@/lib/realtimeMetricAlerts";
import { cn, formatDuration, formatInTenantTimezone, formatPercent } from "@/lib/utils";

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

function formatLongestWait(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return `${m}m ${s}s`;
}

const KPI_ITEMS: {
  metricKey: string;
  label: string;
  format: (v: number) => string;
  fallbackClass?: string;
}[] = [
  { metricKey: "calls_today", label: "Calls Today", format: (v) => Math.round(v).toLocaleString() },
  { metricKey: "calls_active", label: "Active Now", format: (v) => Math.round(v).toLocaleString() },
  {
    metricKey: "abandon_rate_today",
    label: "Abandon Rate",
    format: (v) => formatPercent(v),
  },
  {
    metricKey: "avg_handle_time_today",
    label: "Avg Handle Time",
    format: (v) => formatDuration(v),
  },
  { metricKey: "sla_today", label: "SLA Today", format: (v) => formatPercent(v) },
  { metricKey: "agents_available", label: "Agents Available", format: (v) => Math.round(v).toLocaleString() },
];

const WS_STATUS: Record<string, { dot: string; label: string }> = {
  connected: { dot: "bg-good shadow-[0_0_12px_rgba(16,185,129,0.6)]", label: "Live" },
  reconnecting: { dot: "bg-warn animate-pulse", label: "Reconnecting" },
  offline: { dot: "bg-critical", label: "Offline" },
};

function WallboardContent() {
  useRealtimeDashboard();
  const liveMetrics = useRealtimeStore((s) => s.liveMetrics);
  const connectionStatus = useRealtimeStore((s) => s.connectionStatus);
  const queueStatuses = useRealtimeStore((s) => s.queueStatuses);
  const liveFeed = useRealtimeStore((s) => s.liveFeed);
  const tenant = useTenantStore((s) => s.tenant);
  const thresholdControls = useRealtimeThresholds();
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
  const status = WS_STATUS[connectionStatus] ?? WS_STATUS.offline;

  return (
    <div className="relative flex h-screen w-screen flex-col overflow-hidden bg-brand-950 text-white">
      <div className="pointer-events-none absolute inset-0 bg-mesh-dark opacity-80" aria-hidden />
      <div
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(14,165,233,0.15),transparent_55%)]"
        aria-hidden
      />

      <header className="relative z-10 flex shrink-0 items-center justify-between border-b border-white/10 px-8 py-5">
        <div className="flex items-center gap-4">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-white/10">
            <Radio className="h-5 w-5 text-accent" />
          </div>
          <div>
            <p className="font-display text-xl font-semibold tracking-tight">
              {tenant?.name ?? "Contact Centre"}
            </p>
            <p className="text-sm text-slate-400">Live operations wallboard</p>
          </div>
        </div>
        <div className="flex items-center gap-5">
          {thresholdControls ? (
            <ConfigureThresholdsButton onClick={thresholdControls.openThresholdConfig} />
          ) : null}
          <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium uppercase tracking-wide">
            <span className={cn("h-2 w-2 rounded-full", status.dot)} aria-hidden />
            {status.label}
          </span>
          <time className="font-mono text-2xl font-semibold tabular-nums tracking-tight">{clock}</time>
        </div>
      </header>

      <section className="relative z-10 mx-8 shrink-0 rounded-2xl border border-white/10 bg-white/5 px-6 py-6 backdrop-blur-md" aria-label="Live KPI ticker">
        <div className="grid grid-cols-2 gap-6 md:grid-cols-3 xl:grid-cols-6">
          {KPI_ITEMS.map(({ metricKey, label, format, fallbackClass }) => {
            const value = Number(liveMetrics[metricKey] ?? 0);
            const tierColor = thresholdControls
              ? resolveMetricTierColor(thresholdControls.tierColors, metricKey)
              : null;
            return (
              <div key={metricKey} className="text-center md:text-left">
                <p className="text-[11px] font-semibold uppercase tracking-widest text-slate-500">{label}</p>
                <p
                  className={cn(
                    "font-display mt-1 text-4xl font-semibold tabular-nums tracking-tight",
                    tierValueClass(tierColor) ?? fallbackClass ?? "text-white"
                  )}
                >
                  {format(value)}
                </p>
              </div>
            );
          })}
        </div>
      </section>

      <section className="relative z-10 min-h-0 flex-1 overflow-auto px-8 py-6" aria-label="Queue status">
        {queueStatuses.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-3 text-slate-500">
            <Activity className="h-8 w-8 animate-pulse" />
            <p className="text-sm">Waiting for live queue data…</p>
          </div>
        ) : (
          <div className={cn("grid gap-4", queueGridClass)}>
            {queueStatuses.map((q) => {
              const slaTone =
                q.sla_pct >= 80 ? "border-good/40" : q.sla_pct >= 70 ? "border-warn/40" : "border-critical/40";
              const slaText =
                q.sla_pct >= 80 ? "text-good" : q.sla_pct >= 70 ? "text-warn" : "text-critical";
              return (
                <div
                  key={q.queue_id}
                  className={cn(
                    "rounded-2xl border bg-white/5 p-5 backdrop-blur-sm transition",
                    slaTone,
                    q.waiting > 5 && "ring-1 ring-warn/30"
                  )}
                  aria-label={`Queue ${q.queue_name}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-display text-lg font-semibold">{q.queue_name}</h3>
                    {q.waiting > 0 && (
                      <span className="badge-warning shrink-0">{q.waiting} waiting</span>
                    )}
                  </div>
                  <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
                    <div>
                      <dt className="text-slate-500">Waiting</dt>
                      <dd className="font-display text-2xl font-semibold tabular-nums">{q.waiting}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Longest Wait</dt>
                      <dd className="font-medium">{formatLongestWait(q.longest_wait_seconds)}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">SLA</dt>
                      <dd className={cn("font-display text-xl font-semibold", slaText)}>
                        {formatPercent(q.sla_pct, 0)}
                      </dd>
                    </div>
                    <div>
                      <dt className="flex items-center gap-1 text-slate-500">
                        <Users className="h-3.5 w-3.5" />
                        On Call
                      </dt>
                      <dd className="font-medium">{q.agents_on_call}</dd>
                    </div>
                  </dl>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <section
        className="relative z-10 shrink-0 border-t border-white/10 bg-black/20 px-8 py-5 backdrop-blur-md"
        aria-label="Recent interactions"
      >
        <h2 className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-widest text-slate-400">
          <Activity className="h-3.5 w-3.5" />
          Recent Interactions
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-slate-500">
                <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide">Time</th>
                <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide">Agent</th>
                <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide">Queue</th>
                <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide">Duration</th>
                <th className="pb-2 text-xs font-semibold uppercase tracking-wide">Outcome</th>
              </tr>
            </thead>
            <tbody>
              {feedRows.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-500">
                    No recent interactions
                  </td>
                </tr>
              ) : (
                feedRows.map((row) => (
                  <tr
                    key={row.id}
                    className="border-t border-white/5 transition hover:bg-white/5"
                    style={{ animation: "slideUp 0.35s ease-out" }}
                  >
                    <td className="py-2.5 pr-4 font-mono text-xs text-slate-400">{row.time}</td>
                    <td className="py-2.5 pr-4 font-medium">{row.agent_name}</td>
                    <td className="py-2.5 pr-4 text-slate-300">{row.queue}</td>
                    <td className="py-2.5 pr-4 text-slate-300">{formatDuration(row.duration_seconds)}</td>
                    <td className="py-2.5">
                      <span
                        className={cn(
                          "inline-flex rounded-full px-2 py-0.5 text-xs font-semibold",
                          row.status === "Completed"
                            ? "bg-good/20 text-good"
                            : "bg-critical/20 text-critical"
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
        if (data.user) {
          useAuthStore.setState({ user: data.user });
        }
        setReady(true);
      } catch {
        router.replace("/login?next=/wallboard");
      }
    })();
  }, [router, setTenant]);

  if (!ready) {
    return (
      <div className="flex h-screen w-screen flex-col items-center justify-center gap-4 bg-brand-950 text-slate-400">
        <div className="h-10 w-10 animate-spin rounded-full border-2 border-accent border-t-transparent" />
        <p className="text-sm">Loading wallboard…</p>
      </div>
    );
  }

  return (
    <RealtimeThresholdProvider modalTitle="Configure Thresholds — Wallboard">
      <WallboardContent />
    </RealtimeThresholdProvider>
  );
}
