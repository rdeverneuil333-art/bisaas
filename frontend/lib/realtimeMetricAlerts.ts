import type { MetricDisplayFormat } from "@/components/realtime/AnimatedMetricValue";
import type { LiveMetrics } from "@/stores/realtimeStore";
import { THRESHOLD_EXCLUDED_METRIC_KEYS } from "@/lib/realtimeMetricDefinitions";

export type TierColor = "green" | "orange" | "red";

export type MetricThresholdTier = {
  from: number | null;
  to: number | null;
};

export type MetricThresholdRule = {
  enabled: boolean;
  tiers: Record<TierColor, MetricThresholdTier>;
};

export type MetricThresholdConfig = Record<string, MetricThresholdRule>;

export const THRESHOLD_STORAGE_PREFIX = "ccpulse_live_metric_thresholds";

export const TIER_COLORS: TierColor[] = ["green", "orange", "red"];

export const TIER_LABELS: Record<TierColor, string> = {
  green: "Green",
  orange: "Orange",
  red: "Red",
};

export function thresholdStorageKey(userId: string | undefined): string {
  return userId ? `${THRESHOLD_STORAGE_PREFIX}:${userId}` : `${THRESHOLD_STORAGE_PREFIX}:anonymous`;
}

export const METRIC_ALERT_FORMATS: Record<string, MetricDisplayFormat> = {
  calls_offered: "count",
  calls_answered: "count",
  calls_active: "count",
  queued_now: "count",
  calls_today: "count",
  calls_abandoned: "count",
  true_abandon_rate: "percent",
  true_abandoned: "count",
  short_abandoned: "count",
  max_abandon_wait: "duration",
  abandon_rate_today: "percent",
  avg_handle_time_today: "duration",
  avg_speed_of_answer: "seconds",
  service_level_realtime: "percent",
  answered_within_service_level: "count",
  agents_enabled: "count",
  agents_available: "count",
  agents_occupied_approx: "count",
  agents_in_acw_approx: "count",
};

/** Shared threshold keys across differently named live metric fields. */
export const THRESHOLD_KEY_ALIASES: Record<string, string[]> = {
  abandon_rate_today: ["true_abandon_rate"],
  true_abandon_rate: ["abandon_rate_today"],
  calls_abandoned: ["true_abandoned"],
  true_abandoned: ["calls_abandoned"],
};

export function createEmptyRule(): MetricThresholdRule {
  return {
    enabled: false,
    tiers: {
      green: { from: null, to: null },
      orange: { from: null, to: null },
      red: { from: null, to: null },
    },
  };
}

function isTier(value: unknown): value is MetricThresholdTier {
  if (!value || typeof value !== "object") return false;
  const t = value as MetricThresholdTier;
  return (
    (t.from == null || typeof t.from === "number") && (t.to == null || typeof t.to === "number")
  );
}

function isRule(value: unknown): value is MetricThresholdRule {
  if (!value || typeof value !== "object") return false;
  const rule = value as MetricThresholdRule;
  if (typeof rule.enabled !== "boolean" || !rule.tiers) return false;
  return TIER_COLORS.every((color) => isTier(rule.tiers[color]));
}

export function normalizeThresholdConfig(stored: unknown): MetricThresholdConfig {
  if (!stored || typeof stored !== "object") return {};
  const result: MetricThresholdConfig = {};
  for (const [key, val] of Object.entries(stored as Record<string, unknown>)) {
    if (THRESHOLD_EXCLUDED_METRIC_KEYS.has(key)) continue;
    if (isRule(val)) result[key] = val;
  }
  return result;
}

export function getMetricNumericValue(metrics: LiveMetrics, key: string): number | null {
  const raw = metrics[key];
  if (raw == null || raw === "") return null;
  const n = Number(raw);
  return Number.isNaN(n) ? null : n;
}

function tierIsConfigured(tier: MetricThresholdTier): boolean {
  return tier.from != null || tier.to != null;
}

export function ruleHasConfiguredTiers(rule: MetricThresholdRule | undefined): boolean {
  if (!rule?.enabled) return false;
  return TIER_COLORS.some((color) => tierIsConfigured(rule.tiers[color]));
}

function valueInTier(value: number, tier: MetricThresholdTier): boolean {
  if (!tierIsConfigured(tier)) return false;
  if (tier.from != null && value < tier.from) return false;
  if (tier.to != null && value > tier.to) return false;
  return true;
}

export function evaluateMetricTierColor(
  value: number,
  rule: MetricThresholdRule
): TierColor | null {
  if (!rule.enabled) return null;

  const priority: TierColor[] = ["red", "orange", "green"];
  for (const color of priority) {
    if (valueInTier(value, rule.tiers[color])) return color;
  }
  return null;
}

export function evaluateLiveMetricTiers(
  metrics: LiveMetrics,
  config: MetricThresholdConfig,
  definitions: { key: string; label: string }[]
): Record<string, TierColor> {
  const colors: Record<string, TierColor> = {};

  for (const def of definitions) {
    const rule = config[def.key];
    if (!ruleHasConfiguredTiers(rule)) continue;

    const value = getMetricNumericValue(metrics, def.key);
    if (value == null) continue;

    const color = evaluateMetricTierColor(value, rule);
    if (color) colors[def.key] = color;
  }

  return colors;
}

export function resolveMetricTierColor(
  tierColors: Record<string, TierColor>,
  metricKey: string
): TierColor | null {
  if (tierColors[metricKey]) return tierColors[metricKey];
  for (const alias of THRESHOLD_KEY_ALIASES[metricKey] ?? []) {
    if (tierColors[alias]) return tierColors[alias];
  }
  return null;
}

export function tierValueClass(color: TierColor | undefined | null): string | undefined {
  if (color === "green") return "text-good";
  if (color === "orange") return "text-warn";
  if (color === "red") return "text-critical";
  return undefined;
}

export function tierValueClassDark(color: TierColor | undefined | null): string | undefined {
  if (color === "green") return "text-green-400";
  if (color === "orange") return "text-amber-400";
  if (color === "red") return "text-red-400";
  return undefined;
}

export function tierBorderClass(color: TierColor | undefined | null): string {
  if (color === "green") return "border-good/50 ring-1 ring-good/20 bg-good/[0.06]";
  if (color === "orange") return "border-warn/50 ring-1 ring-warn/20 bg-warn/[0.06]";
  if (color === "red") return "border-critical/50 ring-1 ring-critical/20 bg-critical/[0.06]";
  return "";
}
