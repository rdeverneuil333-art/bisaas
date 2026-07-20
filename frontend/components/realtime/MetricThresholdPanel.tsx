"use client";

import { cn } from "@/lib/utils";
import {
  createEmptyRule,
  METRIC_ALERT_FORMATS,
  TIER_COLORS,
  TIER_LABELS,
  type MetricThresholdConfig,
  type MetricThresholdRule,
  type MetricThresholdTier,
  type TierColor,
} from "@/lib/realtimeMetricAlerts";
import { CheckboxListActions } from "@/components/ui/CheckboxListActions";

type MetricDef = { key: string; label: string; group: string };

type Props = {
  definitions: MetricDef[];
  config: MetricThresholdConfig;
  onChange: (config: MetricThresholdConfig) => void;
};

const GROUP_ORDER = [
  "Service Level",
  "Abandonment",
  "Volume",
  "Speed and Efficiency",
  "Agents",
];

const TIER_DOT: Record<TierColor, string> = {
  green: "bg-good",
  orange: "bg-warn",
  red: "bg-critical",
};

function unitHint(key: string): string {
  const format = METRIC_ALERT_FORMATS[key] ?? "count";
  if (format === "percent") return "%";
  if (format === "seconds" || format === "duration") return "s";
  return "";
}

function parseBound(raw: string): number | null {
  if (raw.trim() === "") return null;
  const n = Number(raw);
  return Number.isNaN(n) ? null : n;
}

export function MetricThresholdPanel({ definitions, config, onChange }: Props) {
  const grouped = GROUP_ORDER.map((group) => ({
    group,
    metrics: definitions.filter((m) => m.group === group),
  })).filter((g) => g.metrics.length > 0);

  const updateRule = (key: string, patch: Partial<MetricThresholdRule>) => {
    onChange({
      ...config,
      [key]: {
        ...(config[key] ?? createEmptyRule()),
        ...patch,
      },
    });
  };

  const updateTier = (key: string, color: TierColor, patch: Partial<MetricThresholdTier>) => {
    const rule = config[key] ?? createEmptyRule();
    onChange({
      ...config,
      [key]: {
        ...rule,
        tiers: {
          ...rule.tiers,
          [color]: { ...rule.tiers[color], ...patch },
        },
      },
    });
  };

  const clearMetric = (key: string) => {
    const next = { ...config };
    delete next[key];
    onChange(next);
  };

  const enabledCount = definitions.filter((metric) => (config[metric.key] ?? createEmptyRule()).enabled).length;

  const selectAllThresholds = () => {
    const next = { ...config };
    for (const metric of definitions) {
      next[metric.key] = {
        ...(config[metric.key] ?? createEmptyRule()),
        enabled: true,
      };
    }
    onChange(next);
  };

  const unselectAllThresholds = () => {
    const next = { ...config };
    for (const metric of definitions) {
      next[metric.key] = {
        ...(config[metric.key] ?? createEmptyRule()),
        enabled: false,
      };
    }
    onChange(next);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="text-xs text-slate-500">
          Define three value ranges per metric. The tile colour updates live when the current value
          falls within a range. Leave min or max empty for an open bound.
        </p>
        <CheckboxListActions
          totalCount={definitions.length}
          selectedCount={enabledCount}
          onSelectAll={selectAllThresholds}
          onUnselectAll={unselectAllThresholds}
        />
      </div>

      {grouped.map(({ group, metrics }) => (
        <div key={group}>
          <p className="mb-2 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
            {group}
          </p>
          <div className="space-y-3">
            {metrics.map((metric) => {
              const rule = config[metric.key] ?? createEmptyRule();
              const unit = unitHint(metric.key);

              return (
                <div
                  key={metric.key}
                  className={cn(
                    "rounded-lg border p-3",
                    rule.enabled
                      ? "border-brand-200 bg-brand-50/50 dark:border-brand-800 dark:bg-brand-950/30"
                      : "border-slate-200 dark:border-slate-700"
                  )}
                >
                  <div className="flex items-center justify-between gap-3">
                    <label className="flex flex-1 cursor-pointer items-center justify-between gap-3">
                      <span className="text-sm font-medium">{metric.label}</span>
                      <input
                        type="checkbox"
                        checked={rule.enabled}
                        onChange={(e) => updateRule(metric.key, { enabled: e.target.checked })}
                        className="h-4 w-4 rounded border"
                        aria-label={`Enable threshold colours for ${metric.label}`}
                      />
                    </label>
                    {config[metric.key] ? (
                      <button
                        type="button"
                        onClick={() => clearMetric(metric.key)}
                        className="text-xs text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
                      >
                        Clear
                      </button>
                    ) : null}
                  </div>

                  {rule.enabled ? (
                    <div className="mt-3 space-y-2">
                      {TIER_COLORS.map((color) => (
                        <div
                          key={color}
                          className="grid grid-cols-[auto_1fr_1fr] items-center gap-2"
                        >
                          <span className="flex items-center gap-1.5 text-xs font-medium capitalize text-slate-600 dark:text-slate-300">
                            <span className={cn("h-2.5 w-2.5 rounded-full", TIER_DOT[color])} />
                            {TIER_LABELS[color]}
                          </span>
                          <label className="text-[10px] text-slate-500">
                            Min{unit ? ` (${unit})` : ""}
                            <input
                              type="number"
                              value={rule.tiers[color].from ?? ""}
                              onChange={(e) =>
                                updateTier(metric.key, color, { from: parseBound(e.target.value) })
                              }
                              className="mt-0.5 w-full rounded border px-2 py-1 text-sm dark:bg-slate-800"
                              placeholder="—"
                            />
                          </label>
                          <label className="text-[10px] text-slate-500">
                            Max{unit ? ` (${unit})` : ""}
                            <input
                              type="number"
                              value={rule.tiers[color].to ?? ""}
                              onChange={(e) =>
                                updateTier(metric.key, color, { to: parseBound(e.target.value) })
                              }
                              className="mt-0.5 w-full rounded border px-2 py-1 text-sm dark:bg-slate-800"
                              placeholder="—"
                            />
                          </label>
                        </div>
                      ))}
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}
