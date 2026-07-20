"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Radio } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useRealtimeDashboard } from "@/hooks/useRealtimeDashboard";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { useAuthStore } from "@/stores/authStore";
import { useTenantStore } from "@/stores/tenantStore";
import { getAccessTokenFromCookie } from "@/lib/authCookies";
import { apiClient } from "@/services/apiClient";
import { ConfigureThresholdsButton } from "@/components/realtime/ConfigureThresholdsButton";
import { RealtimeThresholdProvider, useRealtimeThresholds } from "@/components/realtime/RealtimeThresholdProvider";
import { DashboardWidgetCard } from "@/components/dashboards/DashboardWidget";
import { cn, formatInTenantTimezone } from "@/lib/utils";
import { decodeJwtExp, isTokenValid } from "@/lib/dashboardUtils";
import type { DashboardRefreshResponse } from "@/types/dashboards";

const WS_STATUS: Record<string, { dot: string; label: string }> = {
  connected: { dot: "bg-good shadow-[0_0_12px_rgba(16,185,129,0.6)]", label: "Live" },
  reconnecting: { dot: "bg-warn animate-pulse", label: "Reconnecting" },
  offline: { dot: "bg-critical", label: "Offline" },
};

function CustomDashboardContent({ dashboardId }: { dashboardId: string }) {
  useRealtimeDashboard();
  const liveMetrics = useRealtimeStore((s) => s.liveMetrics);
  const connectionStatus = useRealtimeStore((s) => s.connectionStatus);
  const tenant = useTenantStore((s) => s.tenant);
  const thresholdControls = useRealtimeThresholds();
  const timezone = tenant?.timezone ?? "UTC";
  const [clock, setClock] = useState(() =>
    formatInTenantTimezone(new Date().toISOString(), timezone, "HH:mm:ss")
  );

  const {
    data: snapshot,
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["dashboard-refresh", dashboardId],
    queryFn: async () => {
      const { data } = await apiClient.post<DashboardRefreshResponse>(`/dashboards/${dashboardId}/refresh`);
      return data;
    },
    refetchInterval: (query) => (query.state.data?.refresh_interval_seconds ?? 30) * 1000,
  });

  useEffect(() => {
    const id = setInterval(() => {
      setClock(formatInTenantTimezone(new Date().toISOString(), timezone, "HH:mm:ss"));
    }, 1000);
    return () => clearInterval(id);
  }, [timezone]);

  const status = WS_STATUS[connectionStatus] ?? WS_STATUS.offline;

  const liveValueForWidget = useCallback(
    (realtimeKey?: string | null) => {
      if (!realtimeKey) return undefined;
      const raw = liveMetrics[realtimeKey];
      return raw == null ? undefined : Number(raw);
    },
    [liveMetrics]
  );

  const gridClass = useMemo(() => {
    const count = snapshot?.widgets.length ?? 0;
    if (count <= 2) return "grid-cols-1 md:grid-cols-2";
    if (count <= 4) return "grid-cols-2";
    if (count <= 6) return "grid-cols-2 xl:grid-cols-3";
    return "grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4";
  }, [snapshot?.widgets.length]);

  return (
    <div className="dark relative flex h-screen w-screen flex-col overflow-hidden bg-brand-950 text-white">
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
              {snapshot?.name ?? "Custom Dashboard"}
            </p>
            <p className="text-sm text-slate-400">
              {tenant?.name ?? "Contact Centre"} · Real-time metrics
            </p>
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
          {snapshot?.refreshed_at && (
            <span className="hidden text-xs text-slate-500 md:inline">
              Updated {new Date(snapshot.refreshed_at).toLocaleTimeString()}
            </span>
          )}
          <time className="font-mono text-2xl font-semibold tabular-nums tracking-tight">{clock}</time>
        </div>
      </header>

      <main className="relative z-10 min-h-0 flex-1 overflow-auto px-8 py-6">
        {isLoading && (
          <div className="flex h-full items-center justify-center gap-3 text-slate-400">
            <div className="h-8 w-8 animate-spin rounded-full border-2 border-accent border-t-transparent" />
            <p>Loading dashboard…</p>
          </div>
        )}
        {isError && (
          <div className="flex h-full flex-col items-center justify-center gap-4 text-slate-400">
            <p>Could not load dashboard metrics.</p>
            <button
              type="button"
              onClick={() => void refetch()}
              className="rounded-lg border border-white/20 px-4 py-2 text-sm hover:bg-white/10"
            >
              Retry
            </button>
          </div>
        )}
        {snapshot && snapshot.widgets.length === 0 && (
          <div className="flex h-full items-center justify-center text-slate-500">
            No metrics configured for this dashboard.
          </div>
        )}
        {snapshot && snapshot.widgets.length > 0 && (
          <div className={cn("grid gap-4", gridClass)}>
            {snapshot.widgets.map((widget) => (
              <DashboardWidgetCard
                key={widget.metric_id}
                widget={widget}
                liveValue={liveValueForWidget(widget.realtime_key)}
                dark
              />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}

export default function DisplayDashboardPage() {
  const router = useRouter();
  const params = useParams();
  const dashboardId = String(params.dashboardId ?? "");
  const setTenant = useTenantStore((s) => s.setTenant);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const token = getAccessTokenFromCookie();
    if (!isTokenValid(token)) {
      router.replace(`/login?next=/display/${dashboardId}`);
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
        router.replace(`/login?next=/display/${dashboardId}`);
      }
    })();
  }, [router, setTenant, dashboardId]);

  if (!ready) {
    return (
      <div className="flex h-screen w-screen flex-col items-center justify-center gap-4 bg-brand-950 text-slate-400">
        <div className="h-10 w-10 animate-spin rounded-full border-2 border-accent border-t-transparent" />
        <p className="text-sm">Loading dashboard…</p>
      </div>
    );
  }

  return (
    <RealtimeThresholdProvider modalTitle="Configure Thresholds">
      <CustomDashboardContent dashboardId={dashboardId} />
    </RealtimeThresholdProvider>
  );
}
