import { formatDuration, formatInTenantTimezone, formatPercent } from "@/lib/utils";

export function decodeJwtExp(token: string): number | null {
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

export function isTokenValid(token: string | null | undefined): boolean {
  if (!token) return false;
  const exp = decodeJwtExp(token);
  if (exp === null) return true;
  return exp * 1000 > Date.now();
}

export function todayRangeIso(): { date_from: string; date_to: string } {
  const now = new Date();
  const start = new Date(now);
  start.setHours(0, 0, 0, 0);
  return { date_from: start.toISOString(), date_to: now.toISOString() };
}

export function performanceTextClass(
  value: number,
  target: number,
  higherIsBetter = true
): string {
  if (!Number.isFinite(value) || !Number.isFinite(target)) return "text-white";
  const meets = higherIsBetter ? value >= target : value <= target;
  if (meets) return "text-green-400";
  const gap = higherIsBetter
    ? ((target - value) / Math.max(target, 1)) * 100
    : ((value - target) / Math.max(target, 1)) * 100;
  if (gap <= 5) return "text-amber-400";
  return "text-red-400";
}

export function slaBorderClass(value: number, target: number): string {
  if (value >= target) return "border-green-500/50";
  if (value >= target - 5) return "border-amber-500/50";
  return "border-red-500/50";
}

export function slaStatusBadge(value: number, target: number): {
  label: string;
  className: string;
} {
  if (value >= target) return { label: "ON TARGET", className: "bg-green-500/20 text-green-400" };
  if (value >= target - 5) return { label: "AT RISK", className: "bg-amber-500/20 text-amber-400" };
  return { label: "BREACHED", className: "bg-red-500/20 text-red-400" };
}

export function formatWait(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return `${m}m ${s}s`;
}

export function agentInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

export function formatDashboardClock(iso: string, timezone: string): string {
  const date = formatInTenantTimezone(iso, timezone, "dd MMM yyyy");
  const time = formatInTenantTimezone(iso, timezone, "HH:mm:ss");
  return `${date} · ${time}`;
}

export function formatPercentValue(value: number, digits = 1): string {
  return formatPercent(value, digits);
}

export function formatMetricValue(value: number, unit?: "percent" | "seconds" | "count"): string {
  if (unit === "percent") return formatPercent(value);
  if (unit === "seconds") return formatDuration(value);
  return Math.round(value).toLocaleString();
}

export const WS_STATUS: Record<string, { dot: string; label: string }> = {
  connected: { dot: "bg-green-400 shadow-[0_0_8px_rgba(74,222,128,0.6)]", label: "Live" },
  reconnecting: { dot: "bg-amber-400 animate-pulse", label: "Reconnecting" },
  offline: { dot: "bg-red-400", label: "Offline" },
};

export const CHART_COLORS = ["#38bdf8", "#34d399", "#fbbf24", "#f87171", "#a78bfa", "#fb7185"];
