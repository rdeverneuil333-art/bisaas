"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useUiStore, type DateRangePreset } from "@/stores/uiStore";

const PRESETS: { id: DateRangePreset; label: string }[] = [
  { id: "today", label: "Today" },
  { id: "yesterday", label: "Yesterday" },
  { id: "last7", label: "Last 7 Days" },
  { id: "last30", label: "Last 30 Days" },
  { id: "thisMonth", label: "This Month" },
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
    <div className="flex flex-wrap items-center gap-2" aria-label="Date range picker">
      {PRESETS.map((p) => (
        <button
          key={p.id}
          type="button"
          onClick={() => applyPreset(p.id)}
          className={`rounded-full px-3 py-1 text-xs font-medium focus-visible:ring-2 focus-visible:ring-brand-500 ${
            dateRange.preset === p.id
              ? "bg-brand-600 text-white"
              : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200"
          }`}
          aria-pressed={dateRange.preset === p.id}
          aria-label={`Date range preset: ${p.label}`}
        >
          {p.label}
        </button>
      ))}
      {dateRange.preset === "custom" && (
        <>
          <input
            type="date"
            aria-label="Start date"
            className="rounded border px-2 py-1 text-xs focus-visible:ring-2 focus-visible:ring-brand-500 dark:bg-slate-800"
            onChange={(e) => {
              setDateRange({
                ...dateRange,
                from: new Date(e.target.value).toISOString(),
              });
              void qc.invalidateQueries();
            }}
          />
          <input
            type="date"
            aria-label="End date"
            className="rounded border px-2 py-1 text-xs focus-visible:ring-2 focus-visible:ring-brand-500 dark:bg-slate-800"
            onChange={(e) => {
              setDateRange({
                ...dateRange,
                to: new Date(e.target.value).toISOString(),
              });
              void qc.invalidateQueries();
            }}
          />
        </>
      )}
    </div>
  );
}
