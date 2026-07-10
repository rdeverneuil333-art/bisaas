"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useUiStore, type DateRangePreset } from "@/stores/uiStore";
import { cn } from "@/lib/utils";

const PRESETS: { id: DateRangePreset; label: string }[] = [
  { id: "today", label: "Today" },
  { id: "yesterday", label: "Yesterday" },
  { id: "last7", label: "7D" },
  { id: "last30", label: "30D" },
  { id: "thisMonth", label: "Month" },
  { id: "custom", label: "Custom" },
];

function rangeForPreset(preset: DateRangePreset): { from: Date; to: Date } {
  const now = new Date();
  const end = new Date(now);
  end.setHours(23, 59, 59, 999);
  const start = new Date(now);
  start.setHours(0, 0, 0, 0);
  switch (preset) {
    case "today":
      return { from: start, to: end };
    case "yesterday": {
      start.setDate(start.getDate() - 1);
      end.setDate(end.getDate() - 1);
      return { from: start, to: end };
    }
    case "last7":
      start.setDate(start.getDate() - 6);
      return { from: start, to: end };
    case "last30":
      start.setDate(start.getDate() - 29);
      return { from: start, to: end };
    case "thisMonth":
      start.setDate(1);
      return { from: start, to: end };
    default:
      start.setDate(start.getDate() - 6);
      return { from: start, to: end };
  }
}

export function DateRangePicker() {
  const dateRange = useUiStore((s) => s.dateRange);
  const setDateRange = useUiStore((s) => s.setDateRange);
  const qc = useQueryClient();

  const applyPreset = (preset: DateRangePreset) => {
    const { from, to } = rangeForPreset(preset);
    setDateRange({ preset, from: from.toISOString(), to: to.toISOString() });
    void qc.invalidateQueries();
  };

  return (
    <div
      className="inline-flex flex-wrap items-center gap-1 rounded-xl border border-slate-200/80 bg-slate-50/80 p-1 dark:border-slate-600 dark:bg-brand-900/40"
      aria-label="Date range picker"
    >
      {PRESETS.map((p) => (
        <button
          key={p.id}
          type="button"
          onClick={() => applyPreset(p.id)}
          className={cn(
            "rounded-lg px-2.5 py-1.5 text-xs font-medium transition-all duration-200",
            dateRange.preset === p.id
              ? "bg-white text-brand-700 shadow-sm dark:bg-brand-800 dark:text-white"
              : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
          )}
          aria-pressed={dateRange.preset === p.id}
          aria-label={`Date range preset: ${p.label}`}
        >
          {p.label}
        </button>
      ))}
      {dateRange.preset === "custom" && (
        <div className="flex items-center gap-1 px-1">
          <input
            type="date"
            aria-label="Start date"
            className="rounded-lg border-0 bg-white px-2 py-1 text-xs shadow-sm dark:bg-brand-800"
            onChange={(e) => {
              setDateRange({ ...dateRange, from: new Date(e.target.value).toISOString() });
              void qc.invalidateQueries();
            }}
          />
          <span className="text-xs text-slate-400">–</span>
          <input
            type="date"
            aria-label="End date"
            className="rounded-lg border-0 bg-white px-2 py-1 text-xs shadow-sm dark:bg-brand-800"
            onChange={(e) => {
              setDateRange({ ...dateRange, to: new Date(e.target.value).toISOString() });
              void qc.invalidateQueries();
            }}
          />
        </div>
      )}
    </div>
  );
}
