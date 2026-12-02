export type SnapshotKpis = {
  total_today?: number;
  active_now?: number;
  abandon_rate_today?: number;
  avg_handle_time_today?: number;
  sla_today?: number;
  agents_available?: number;
  calls_offered?: number;
  calls_answered?: number;
  short_abandoned?: number;
  true_abandoned?: number;
  true_abandon_rate?: number;
  avg_speed_of_answer?: number;
  max_abandon_wait?: number | null;
  service_level_realtime?: number;
  sla_calls_answered?: number;
  agents_occupied_approx?: number;
  agents_in_acw_approx?: number;
  realtime_sla_seconds?: number;
  realtime_sla_percent?: number;
  short_abandon_threshold?: number;
  queued_now?: number;
  agents_enabled?: number;
  service_level_method?: string;
  /** service_level_realtime__<method> and sla_today__<method>, one per Service Level calculation. */
  [key: `${string}__${string}`]: number | undefined;
};

export function mapKpisToLiveMetrics(
  kpis: SnapshotKpis
): Record<string, number | string | null> {
  // Every Service Level calculation, so each view can show the one its viewer selected.
  const perMethod: Record<string, number> = {};
  for (const [k, v] of Object.entries(kpis)) {
    if (k.includes("__") && typeof v === "number") perMethod[k] = v;
  }
  return {
    ...perMethod,
    calls_today: Number(kpis.total_today ?? 0),
    calls_active: Number(kpis.active_now ?? 0),
    abandon_rate_today: Number(kpis.abandon_rate_today ?? 0),
    avg_handle_time_today: Number(kpis.avg_handle_time_today ?? 0),
    sla_today: Number(kpis.sla_today ?? 0),
    agents_available: Number(kpis.agents_available ?? 0),
    calls_offered: Number(kpis.calls_offered ?? 0),
    calls_answered: Number(kpis.calls_answered ?? 0),
    short_abandoned: Number(kpis.short_abandoned ?? 0),
    true_abandoned: Number(kpis.true_abandoned ?? 0),
    calls_abandoned: Number(kpis.true_abandoned ?? 0),
    true_abandon_rate: Number(kpis.true_abandon_rate ?? 0),
    avg_speed_of_answer: Number(kpis.avg_speed_of_answer ?? 0),
    max_abandon_wait:
      kpis.max_abandon_wait == null ? null : Number(kpis.max_abandon_wait),
    service_level_realtime: Number(kpis.service_level_realtime ?? 0),
    answered_within_service_level: Number(kpis.sla_calls_answered ?? 0),
    agents_occupied_approx: Number(kpis.agents_occupied_approx ?? 0),
    agents_in_acw_approx: Number(kpis.agents_in_acw_approx ?? 0),
    realtime_sla_seconds: Number(kpis.realtime_sla_seconds ?? 20),
    realtime_sla_percent: Number(kpis.realtime_sla_percent ?? 80),
    short_abandon_threshold: Number(kpis.short_abandon_threshold ?? 10),
    queued_now: Number(kpis.queued_now ?? 0),
    agents_enabled: Number(kpis.agents_enabled ?? 0),
  };
}
