"use client";

import { useMemo, useState } from "react";
import { ChevronDown, Search, X } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  METRIC_PRESETS,
  UNIT_LABELS,
  matchesMetricFilter,
  type MetricFilterKind,
} from "@/lib/metricPresets";
import type { MetricCatalogResponse } from "@/types/reports";
import {
  canAddReportMetric,
  validateReportSelection,
  activeReportFamilies,
} from "@/lib/metricCompatibility";
import {
  CheckboxListActions,
  countSelected,
  mergeSelections,
  removeSelections,
} from "@/components/ui/CheckboxListActions";

const FILTER_CHIPS: { id: MetricFilterKind; label: string }[] = [
  { id: "all", label: "All" },
  { id: "kpi", label: "KPIs" },
  { id: "rate", label: "Rates" },
  { id: "trend", label: "Trends" },
  { id: "outbound", label: "Outbound" },
];

type Props = {
  catalog: MetricCatalogResponse | undefined;
  selected: string[];
  onChange: (metricIds: string[]) => void;
  title?: string;
  description?: string;
  hideHeader?: boolean;
  mode?: "default" | "report";
  groupBy?: string;
};

export function MetricPickerPanel({
  catalog,
  selected,
  onChange,
  title = "Metrics",
  description,
  hideHeader = false,
  mode = "default",
  groupBy = "summary",
}: Props) {
  const [search, setSearch] = useState("");
  const [filterKind, setFilterKind] = useState<MetricFilterKind>("all");
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  const filteredCategories = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!catalog) return [];
    return catalog.categories
      .map((category) => ({
        ...category,
        metrics: category.metrics.filter((metric) => {
          if (!matchesMetricFilter(metric, filterKind)) return false;
          if (!query) return true;
          return (
            metric.id.toLowerCase().includes(query) ||
            metric.label.toLowerCase().includes(query) ||
            metric.description.toLowerCase().includes(query)
          );
        }),
      }))
      .filter((category) => category.metrics.length > 0);
  }, [catalog, search, filterKind]);

  const visibleMetricIds = useMemo(
    () => filteredCategories.flatMap((category) => category.metrics.map((metric) => metric.id)),
    [filteredCategories]
  );

  const compatibilityIssues = useMemo(() => {
    if (mode !== "report" || selected.length === 0) return [];
    return validateReportSelection(selected, groupBy, catalog);
  }, [mode, selected, groupBy, catalog]);

  const activeFamilies = useMemo(() => {
    if (mode !== "report" || selected.length === 0) return [];
    return activeReportFamilies(selected, catalog);
  }, [mode, selected, catalog]);

  const defaultDescription =
    description ??
    `${catalog?.total_count ?? 0} contact-centre metrics available · ${selected.length} selected`;

  const toggleCategory = (name: string) => {
    setCollapsed((prev) => ({ ...prev, [name]: !prev[name] }));
  };

  const isCategoryOpen = (name: string) => collapsed[name] !== true;

  const applyPreset = (metricIds: string[]) => {
    if (mode !== "report" || !catalog) {
      onChange(metricIds);
      return;
    }
    const compatible: string[] = [];
    for (const id of metricIds) {
      if (canAddReportMetric(compatible, id, groupBy, catalog).allowed) {
        compatible.push(id);
      }
    }
    onChange(compatible);
  };

  const mergeCompatibleSelections = (current: string[], ids: string[]) => {
    if (mode !== "report" || !catalog) {
      return mergeSelections(current, ids);
    }
    const next = [...current];
    for (const id of ids) {
      if (!next.includes(id) && canAddReportMetric(next, id, groupBy, catalog).allowed) {
        next.push(id);
      }
    }
    return next;
  };

  return (
    <div className="space-y-4">
      {mode === "report" && selected.length > 0 && (
        <div className="rounded-xl border border-brand-200/70 bg-brand-50/40 p-3 dark:border-brand-800 dark:bg-brand-950/30">
          <p className="text-xs font-semibold uppercase tracking-wide text-brand-700 dark:text-accent">
            Active report context
          </p>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
            {activeFamilies.length > 0
              ? activeFamilies.join(" · ")
              : "Select metrics from a single compatible reporting family."}
          </p>
        </div>
      )}

      {mode === "report" && compatibilityIssues.length > 0 && (
        <div
          role="alert"
          className="rounded-xl border border-warn/30 bg-warn-light/40 p-3 text-sm text-slate-700 dark:border-amber-800 dark:bg-amber-950/30 dark:text-slate-200"
        >
          <p className="font-semibold text-warn-dark dark:text-amber-300">Incompatible report selection</p>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            {compatibilityIssues.map((issue, index) => (
              <li key={`${issue.code}-${index}`}>
                {issue.label_a && issue.label_b
                  ? `${issue.label_a} + ${issue.label_b}: ${issue.explanation}`
                  : issue.explanation}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        {hideHeader ? (
          <p className="text-sm text-slate-500">{defaultDescription}</p>
        ) : (
          <div>
            <h3 className="section-title text-base">{title}</h3>
            <p className="section-subtitle mt-1">{defaultDescription}</p>
          </div>
        )}
        <CheckboxListActions
          totalCount={visibleMetricIds.length}
          selectedCount={countSelected(selected, visibleMetricIds)}
          onSelectAll={() => onChange(mergeCompatibleSelections(selected, visibleMetricIds))}
          onUnselectAll={() => onChange(removeSelections(selected, visibleMetricIds))}
        />
      </div>

      {selected.length > 0 && (
        <div className="flex flex-wrap gap-2 rounded-xl border border-brand-200/60 bg-brand-50/50 p-3 dark:border-brand-800 dark:bg-brand-950/30">
          {selected.slice(0, 12).map((id) => {
            const label =
              catalog?.categories.flatMap((c) => c.metrics).find((m) => m.id === id)?.label ?? id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => onChange(selected.filter((item) => item !== id))}
                className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1 text-xs font-medium text-brand-800 shadow-sm transition hover:bg-brand-100 dark:bg-brand-900 dark:text-accent dark:hover:bg-brand-800"
              >
                {label}
                <X className="h-3 w-3 opacity-60" aria-hidden />
              </button>
            );
          })}
          {selected.length > 12 && (
            <span className="self-center text-xs text-slate-500">+{selected.length - 12} more</span>
          )}
        </div>
      )}

      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Quick presets</p>
        <div className="flex flex-wrap gap-2">
          {METRIC_PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              title={preset.description}
              onClick={() => applyPreset(preset.metrics)}
              className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-brand-300 hover:bg-brand-50 dark:border-slate-600 dark:bg-brand-900/40 dark:text-slate-200 dark:hover:border-brand-700"
            >
              {preset.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search metrics by name or keyword…"
            className="input-field pl-9"
            aria-label="Search metrics"
          />
        </div>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Metric type filters">
          {FILTER_CHIPS.map((chip) => (
            <button
              key={chip.id}
              type="button"
              onClick={() => setFilterKind(chip.id)}
              className={cn(
                "rounded-full px-3 py-1.5 text-xs font-medium transition",
                filterKind === chip.id
                  ? "bg-brand-600 text-white shadow-sm"
                  : "border border-slate-200 bg-white text-slate-600 hover:border-slate-300 dark:border-slate-600 dark:bg-brand-900/40 dark:text-slate-300"
              )}
              aria-pressed={filterKind === chip.id}
            >
              {chip.label}
            </button>
          ))}
        </div>
      </div>

      <div className="max-h-[32rem] space-y-3 overflow-y-auto pr-1">
        {!catalog && <p className="text-sm text-slate-500">Loading metric catalog…</p>}
        {catalog && filteredCategories.length === 0 && (
          <p className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-sm text-slate-500 dark:border-slate-700">
            No metrics match your search or filter.
          </p>
        )}
        {filteredCategories.map((category) => {
          const categoryIds = category.metrics.map((metric) => metric.id);
          const open = isCategoryOpen(category.name);
          return (
            <section
              key={category.name}
              className="overflow-hidden rounded-xl border border-slate-200/80 bg-white dark:border-slate-700/60 dark:bg-brand-900/20"
            >
              <div className="flex items-center gap-2 border-b border-slate-100 px-3 py-2 dark:border-slate-700/60">
                <button
                  type="button"
                  onClick={() => toggleCategory(category.name)}
                  className="flex min-w-0 flex-1 items-center gap-2 text-left"
                  aria-expanded={open}
                >
                  <ChevronDown
                    className={cn("h-4 w-4 shrink-0 text-slate-400 transition", open && "rotate-180")}
                    aria-hidden
                  />
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-900 dark:text-white">{category.name}</p>
                    <p className="text-xs text-slate-500">
                      {countSelected(selected, categoryIds)} of {category.metrics.length} selected
                    </p>
                  </div>
                </button>
                <CheckboxListActions
                  totalCount={category.metrics.length}
                  selectedCount={countSelected(selected, categoryIds)}
                  onSelectAll={() => onChange(mergeCompatibleSelections(selected, categoryIds))}
                  onUnselectAll={() => onChange(removeSelections(selected, categoryIds))}
                />
              </div>
              {open && (
                <div className="grid gap-2 p-3 sm:grid-cols-2 xl:grid-cols-3">
                  {category.metrics.map((metric) => {
                    const checked = selected.includes(metric.id);
                    const compatibility =
                      mode === "report"
                        ? canAddReportMetric(selected, metric.id, groupBy, catalog)
                        : { allowed: true };
                    const disabled = !checked && !compatibility.allowed;
                    const unitLabel = UNIT_LABELS[metric.unit ?? "count"] ?? "Metric";
                    return (
                      <label
                        key={metric.id}
                        title={disabled ? compatibility.reason : undefined}
                        className={cn(
                          "flex gap-3 rounded-lg border p-3 transition",
                          disabled
                            ? "cursor-not-allowed border-slate-200/50 bg-slate-50/50 opacity-60 dark:border-slate-800 dark:bg-slate-900/20"
                            : "cursor-pointer",
                          !disabled &&
                            (checked
                              ? "border-brand-300 bg-brand-50/80 dark:border-brand-700 dark:bg-brand-950/40"
                              : "border-slate-200/80 hover:border-slate-300 hover:bg-slate-50/80 dark:border-slate-700 dark:hover:border-slate-600 dark:hover:bg-brand-900/30")
                        )}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          disabled={disabled}
                          onChange={(e) =>
                            onChange(
                              e.target.checked
                                ? [...selected, metric.id]
                                : selected.filter((id) => id !== metric.id)
                            )
                          }
                          className="mt-0.5 rounded border-slate-300 text-brand-600 focus:ring-brand-500 disabled:cursor-not-allowed"
                        />
                        <span className="min-w-0 flex-1">
                          <span className="flex flex-wrap items-center gap-1.5">
                            <span className="text-sm font-medium text-slate-900 dark:text-white">{metric.label}</span>
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-500 dark:bg-slate-800">
                              {unitLabel}
                            </span>
                            {metric.outbound_only && (
                              <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-700 dark:bg-amber-950 dark:text-amber-300">
                                Outbound
                              </span>
                            )}
                            {metric.engine_only && (
                              <span className="rounded bg-violet-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-violet-700 dark:bg-violet-950 dark:text-violet-300">
                                Advanced
                              </span>
                            )}
                          </span>
                          {metric.description ? (
                            <span className="mt-1 block text-xs leading-relaxed text-slate-500">{metric.description}</span>
                          ) : null}
                          {disabled && compatibility.reason ? (
                            <span className="mt-1 block text-xs text-warn-dark dark:text-amber-300">
                              {compatibility.reason}
                            </span>
                          ) : null}
                        </span>
                      </label>
                    );
                  })}
                </div>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
