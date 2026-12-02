import { formatDuration, formatInTenantTimezone, formatPercent } from "@/lib/utils";
import { useTenantStore } from "@/stores/tenantStore";

export { decodeJwtExp, isTokenValid } from "@/lib/jwtUtils";

/** Wall-clock parts of `date` in IANA zone `timeZone`. */
export function zonedParts(date: Date, timeZone: string) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).formatToParts(date);
  const get = (type: string) => Number(parts.find((p) => p.type === type)?.value ?? 0);
  return { year: get("year"), month: get("month"), day: get("day"), hour: get("hour"), minute: get("minute"), second: get("second") };
}

function zoneOffsetMs(date: Date, timeZone: string): number {
  const p = zonedParts(date, timeZone);
  const asUtc = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second);
  return asUtc - Math.floor(date.getTime() / 1000) * 1000;
}

/** The instant of local midnight, in `timeZone`, of the day containing `now`. */
export function zonedMidnight(now: Date, timeZone: string): Date {
  const p = zonedParts(now, timeZone);
  const guess = Date.UTC(p.year, p.month - 1, p.day);
  let instant = guess - zoneOffsetMs(new Date(guess), timeZone);
  instant = guess - zoneOffsetMs(new Date(instant), timeZone);
  return new Date(instant);
}

function tenantTimezone(): string {
  return useTenantStore.getState().tenant?.timezone || "UTC";
}

/** Current hour (0-23) in the tenant's time zone; hourly live buckets use tenant hours. */
export function tenantHour(now: Date = new Date(), timeZone: string = tenantTimezone()): number {
  return zonedParts(now, timeZone).hour;
}

/** Tenant-local midnight to now, the same "today" the live snapshot and backend use. */
export function todayRangeIso(timeZone: string = tenantTimezone()): { date_from: string; date_to: string } {
  const now = new Date();
  return { date_from: zonedMidnight(now, timeZone).toISOString(), date_to: now.toISOString() };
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
