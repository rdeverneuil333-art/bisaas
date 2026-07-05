import type { KpiThreshold } from "@/components/widgets/KPICard";

export function previousPeriodRange(fromIso: string, toIso: string): { from: string; to: string } {
  const from = new Date(fromIso);
  const to = new Date(toIso);
  const spanMs = Math.max(to.getTime() - from.getTime(), 24 * 60 * 60 * 1000);
  const prevTo = new Date(from.getTime());
  const prevFrom = new Date(from.getTime() - spanMs);
  return { from: prevFrom.toISOString(), to: prevTo.toISOString() };
}

export function percentChange(current: number, previous: number): number | undefined {
  if (!Number.isFinite(current) || !Number.isFinite(previous)) return undefined;
  if (previous === 0) return current === 0 ? 0 : 100;
  return ((current - previous) / Math.abs(previous)) * 100;
}

export function trendDirection(delta: number | undefined): "up" | "down" | undefined {
  if (delta === undefined || delta === 0) return undefined;
  return delta > 0 ? "up" : "down";
}

export const KPI_THRESHOLDS: Record<string, KpiThreshold> = {
  total_interactions: { good: 100, warn: 50, higherIsBetter: true },
  abandon_rate: { good: 5, warn: 10, higherIsBetter: false },
  avg_handle_time: { good: 300, warn: 600, higherIsBetter: false },
  service_level: { good: 80, warn: 70, higherIsBetter: true },
  csat_avg: { good: 4.2, warn: 3.8, higherIsBetter: true },
  fcr_rate: { good: 75, warn: 60, higherIsBetter: true },
};
