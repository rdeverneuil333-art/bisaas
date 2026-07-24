"use client";

import { CheckboxListActions } from "@/components/ui/CheckboxListActions";
import {
  LIVE_OPS_SECTIONS,
  metricsForLiveOpsSection,
  type LiveOpsSectionId,
} from "@/lib/liveOpsSections";
import type { RealtimeMetricDefinition } from "@/lib/realtimeMetricDefinitions";

type Props = {
  visibility: Record<string, boolean>;
  sectionVisibility: Record<LiveOpsSectionId, boolean>;
  onToggleMetric: (key: string) => void;
  onToggleSection: (sectionId: LiveOpsSectionId) => void;
  onSelectAll: () => void;
  onUnselectAll: () => void;
  metricDefinitions: RealtimeMetricDefinition[];
};

function countVisibleMetrics(
  visibility: Record<string, boolean>,
  metrics: RealtimeMetricDefinition[]
): number {
  return metrics.filter((metric) => visibility[metric.key] ?? true).length;
}

export function LiveOpsVisibilityPanel({
  visibility,
  sectionVisibility,
  onToggleMetric,
  onToggleSection,
  onSelectAll,
  onUnselectAll,
  metricDefinitions,
}: Props) {
  const visibleSectionCount = LIVE_OPS_SECTIONS.filter(
    (section) => sectionVisibility[section.id] ?? true
  ).length;
  const visibleMetricCount = metricDefinitions.filter(
    (metric) => visibility[metric.key] ?? true
  ).length;
  const totalSelectable = LIVE_OPS_SECTIONS.length + metricDefinitions.length;
  const totalSelected = visibleSectionCount + visibleMetricCount;

  return (
    <div className="space-y-6">
      <CheckboxListActions
        totalCount={totalSelectable}
        selectedCount={totalSelected}
        onSelectAll={onSelectAll}
        onUnselectAll={onUnselectAll}
        size="sm"
      />

      {LIVE_OPS_SECTIONS.map((section) => {
        const sectionMetrics = metricsForLiveOpsSection(section.id);
        const sectionVisible = sectionVisibility[section.id] ?? true;
        const visibleInSection = countVisibleMetrics(visibility, sectionMetrics);

        return (
          <div
            key={section.id}
            className="rounded-xl border border-slate-200/80 bg-slate-50/50 p-4 dark:border-slate-700 dark:bg-slate-800/30"
          >
            <label className="flex cursor-pointer items-start justify-between gap-3">
              <div>
                <span className="text-sm font-semibold text-slate-900 dark:text-white">
                  {section.title}
                </span>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                  {section.subtitle}
                </p>
              </div>
              <input
                type="checkbox"
                checked={sectionVisible}
                onChange={() => onToggleSection(section.id)}
                className="mt-0.5 h-4 w-4 shrink-0 rounded border"
                aria-label={`Show ${section.title} section`}
              />
            </label>

            {sectionMetrics.length > 0 ? (
              <div className="mt-3 space-y-2 border-t border-slate-200/80 pt-3 dark:border-slate-700">
                <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
                  Metrics ({visibleInSection}/{sectionMetrics.length} visible)
                </p>
                {sectionMetrics.map((metric) => (
                  <label
                    key={metric.key}
                    className="flex cursor-pointer items-center justify-between gap-3 pl-1"
                  >
                    <span className="text-sm text-slate-700 dark:text-slate-200">{metric.label}</span>
                    <input
                      type="checkbox"
                      checked={visibility[metric.key] ?? true}
                      onChange={() => onToggleMetric(metric.key)}
                      className="h-4 w-4 rounded border"
                    />
                  </label>
                ))}
              </div>
            ) : (
              <p className="mt-3 border-t border-slate-200/80 pt-3 text-xs text-slate-500 dark:border-slate-700 dark:text-slate-400">
                This section shows the live call activity feed. Use the checkbox above to show or hide
                it on the dashboard.
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}
