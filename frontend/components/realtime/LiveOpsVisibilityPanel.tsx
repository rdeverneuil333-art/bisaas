"use client";

import { ChevronDown, ChevronUp } from "lucide-react";
import { CheckboxListActions } from "@/components/ui/CheckboxListActions";
import {
  LIVE_OPS_SECTIONS,
  metricsForLiveOpsSection,
  type LiveOpsSectionId,
} from "@/lib/liveOpsSections";
import type { RealtimeMetricDefinition } from "@/lib/realtimeMetricDefinitions";
import { cn } from "@/lib/utils";

type Props = {
  visibility: Record<string, boolean>;
  sectionVisibility: Record<LiveOpsSectionId, boolean>;
  sectionOrder: LiveOpsSectionId[];
  onToggleMetric: (key: string) => void;
  onToggleSection: (sectionId: LiveOpsSectionId) => void;
  onMoveSection: (sectionId: LiveOpsSectionId, direction: "up" | "down") => void;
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

const sectionById = Object.fromEntries(LIVE_OPS_SECTIONS.map((section) => [section.id, section])) as Record<
  LiveOpsSectionId,
  (typeof LIVE_OPS_SECTIONS)[number]
>;

export function LiveOpsVisibilityPanel({
  visibility,
  sectionVisibility,
  sectionOrder,
  onToggleMetric,
  onToggleSection,
  onMoveSection,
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

      <p className="text-xs text-slate-500">
        Use the arrows to change section order on the Live Operations dashboard.
      </p>

      {sectionOrder.map((sectionId, index) => {
        const section = sectionById[sectionId];
        if (!section) return null;

        const sectionMetrics = metricsForLiveOpsSection(section.id);
        const sectionVisible = sectionVisibility[section.id] ?? true;
        const visibleInSection = countVisibleMetrics(visibility, sectionMetrics);
        const canMoveUp = index > 0;
        const canMoveDown = index < sectionOrder.length - 1;

        return (
          <div
            key={section.id}
            className="rounded-xl border border-slate-200/80 bg-slate-50/50 p-4 dark:border-slate-700 dark:bg-slate-800/30"
          >
            <div className="flex items-start justify-between gap-3">
              <label className="flex flex-1 cursor-pointer items-start justify-between gap-3">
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
              <div className="flex shrink-0 flex-col gap-0.5">
                <button
                  type="button"
                  onClick={() => onMoveSection(section.id, "up")}
                  disabled={!canMoveUp}
                  className={cn(
                    "rounded p-1 text-slate-500 hover:bg-slate-200/80 hover:text-slate-800 dark:hover:bg-slate-700 dark:hover:text-slate-100",
                    !canMoveUp && "cursor-not-allowed opacity-30"
                  )}
                  aria-label={`Move ${section.title} up`}
                >
                  <ChevronUp className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => onMoveSection(section.id, "down")}
                  disabled={!canMoveDown}
                  className={cn(
                    "rounded p-1 text-slate-500 hover:bg-slate-200/80 hover:text-slate-800 dark:hover:bg-slate-700 dark:hover:text-slate-100",
                    !canMoveDown && "cursor-not-allowed opacity-30"
                  )}
                  aria-label={`Move ${section.title} down`}
                >
                  <ChevronDown className="h-4 w-4" />
                </button>
              </div>
            </div>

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
