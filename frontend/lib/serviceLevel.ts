/** Service Level calculations. Mirrors backend app/metrics/service_level.py. */

export type ServiceLevelMethod = "answered" | "offered" | "offered_minus_short";

export type ServiceLevelOption = {
  id: ServiceLevelMethod;
  label: string;
  formula: string;
  note: string;
};

export const SERVICE_LEVEL_METHODS: ServiceLevelOption[] = [
  {
    id: "answered",
    label: "Answered in target / answered",
    formula: "Inbound calls answered within target / inbound calls answered x 100",
    note: "Abandoned calls do not affect Service Level.",
  },
  {
    id: "offered",
    label: "Answered in target / offered",
    formula: "Inbound calls answered within target / inbound calls offered x 100",
    note: "Every abandoned call lowers Service Level.",
  },
  {
    id: "offered_minus_short",
    label: "Answered in target / (offered - short abandons)",
    formula: "Inbound calls answered within target / (inbound calls offered - short abandons) x 100",
    note: "Abandons within the short-abandon threshold are ignored; longer abandons lower Service Level.",
  },
];

export const DEFAULT_SERVICE_LEVEL_METHOD: ServiceLevelMethod = "answered";

export function isServiceLevelMethod(v: unknown): v is ServiceLevelMethod {
  return typeof v === "string" && SERVICE_LEVEL_METHODS.some((m) => m.id === v);
}

export function serviceLevelOption(method: ServiceLevelMethod): ServiceLevelOption {
  return SERVICE_LEVEL_METHODS.find((m) => m.id === method) ?? SERVICE_LEVEL_METHODS[0];
}

/** Live snapshot value for the selected calculation. ``base`` is "service_level_realtime" or "sla_today". */
export function liveServiceLevel(
  liveMetrics: Record<string, number | string | null | undefined>,
  base: "service_level_realtime" | "sla_today",
  method: ServiceLevelMethod
): number {
  const v = liveMetrics[`${base}__${method}`] ?? liveMetrics[base];
  return Number(v ?? 0);
}

/** Per-queue value for the selected calculation (live queue rows: sla_pct; /metrics/queues: service_level). */
export function rowServiceLevel(
  row: Record<string, unknown>,
  base: "sla_pct" | "service_level",
  method: ServiceLevelMethod
): number {
  const v = row[`${base}__${method}`] ?? row[base];
  return Number(v ?? 0);
}
