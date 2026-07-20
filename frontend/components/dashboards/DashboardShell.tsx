"use client";

import { useEffect, useState } from "react";
import { useRealtimeDashboard } from "@/hooks/useRealtimeDashboard";
import { useDashboardAuth } from "@/hooks/useDashboardAuth";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { useTenantStore } from "@/stores/tenantStore";
import { ConfigureThresholdsButton } from "@/components/realtime/ConfigureThresholdsButton";
import { RealtimeThresholdProvider, useRealtimeThresholds } from "@/components/realtime/RealtimeThresholdProvider";
import { cn, formatInTenantTimezone } from "@/lib/utils";
import { formatDashboardClock, WS_STATUS } from "@/lib/dashboardUtils";

type Props = {
  title: string;
  loginPath: string;
  headerExtra?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  showThresholdConfig?: boolean;
};

function DashboardHeader({
  title,
  headerExtra,
  showThresholdConfig,
}: {
  title: string;
  headerExtra?: React.ReactNode;
  showThresholdConfig?: boolean;
}) {
  const tenant = useTenantStore((s) => s.tenant);
  const timezone = tenant?.timezone ?? "UTC";
  const connectionStatus = useRealtimeStore((s) => s.connectionStatus);
  const thresholdControls = useRealtimeThresholds();
  const [clock, setClock] = useState(() =>
    formatDashboardClock(new Date().toISOString(), timezone)
  );

  useEffect(() => {
    const id = setInterval(() => {
      setClock(formatDashboardClock(new Date().toISOString(), timezone));
    }, 1000);
    return () => clearInterval(id);
  }, [timezone]);

  const status = WS_STATUS[connectionStatus] ?? WS_STATUS.offline;

  return (
    <header className="flex h-10 shrink-0 items-center justify-between border-b border-white/10 bg-gray-950 px-4">
      <div className="flex min-w-0 items-center gap-3">
        <span className="font-display text-sm font-semibold text-sky-400">CCPulse</span>
        <span className="text-white/30">|</span>
        <span className="truncate text-sm font-medium text-white">{title}</span>
        {headerExtra}
      </div>
      <time className="hidden text-xs text-slate-400 md:block">{clock}</time>
      <div className="flex items-center gap-3">
        {showThresholdConfig && thresholdControls ? (
          <ConfigureThresholdsButton onClick={thresholdControls.openThresholdConfig} />
        ) : null}
        <span className="inline-flex items-center gap-1.5 text-xs text-slate-400">
          <span className={cn("h-2 w-2 rounded-full", status.dot)} aria-hidden />
          {status.label}
        </span>
        <span className="max-w-[140px] truncate text-xs text-slate-300">
          {tenant?.name ?? "Contact Centre"}
        </span>
      </div>
    </header>
  );
}

function DashboardLoading() {
  return (
    <div className="flex h-screen flex-col items-center justify-center gap-3 bg-gray-950 text-slate-400">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-sky-400 border-t-transparent" />
      <p className="text-sm">Loading dashboard…</p>
    </div>
  );
}

function DashboardShellContent({
  title,
  headerExtra,
  children,
  className,
  showThresholdConfig,
}: Omit<Props, "loginPath">) {
  return (
    <div className={cn("flex h-screen flex-col overflow-hidden bg-gray-950 text-white", className)}>
      <DashboardHeader
        title={title}
        headerExtra={headerExtra}
        showThresholdConfig={showThresholdConfig}
      />
      <div className="min-h-0 flex-1">{children}</div>
    </div>
  );
}

export function DashboardShell({
  title,
  loginPath,
  headerExtra,
  children,
  className,
  showThresholdConfig = true,
}: Props) {
  const ready = useDashboardAuth(loginPath);
  useRealtimeDashboard();

  if (!ready) return <DashboardLoading />;

  if (!showThresholdConfig) {
    return (
      <DashboardShellContent title={title} headerExtra={headerExtra} className={className} showThresholdConfig={false}>
        {children}
      </DashboardShellContent>
    );
  }

  return (
    <RealtimeThresholdProvider modalTitle={`Configure Thresholds — ${title}`}>
      <DashboardShellContent title={title} headerExtra={headerExtra} className={className} showThresholdConfig>
        {children}
      </DashboardShellContent>
    </RealtimeThresholdProvider>
  );
}

export function KpiTile({
  label,
  value,
  valueClassName,
  metricKey,
}: {
  label: string;
  value: string;
  valueClassName?: string;
  metricKey?: string;
}) {
  const thresholds = useRealtimeThresholds();
  const resolvedClassName =
    metricKey && thresholds ? thresholds.tierClassForMetric(metricKey, valueClassName) : valueClassName;

  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-white/10 bg-white/5 px-3 py-2">
      <p className={cn("font-display text-2xl font-semibold tabular-nums xl:text-3xl", resolvedClassName ?? "text-white")}>
        {value}
      </p>
      <p className="mt-1 text-center text-[10px] font-semibold uppercase tracking-wider text-slate-500">
        {label}
      </p>
    </div>
  );
}
