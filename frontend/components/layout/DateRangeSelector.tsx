"use client";

import type { DateRange, DateRangePreset } from "@/stores/uiStore";
import { cn } from "@/lib/utils";
import {
  DATE_RANGE_PRESETS,
  createDateRangeFromPreset,
  toDateInputValue,
} from "@/lib/dateRangeUtils";

type Props = {
  value: DateRange;
  onChange: (range: DateRange) => void;
  className?: string;
  compact?: boolean;
};

export function DateRangeSelector({ value, onChange, className, compact = false }: Props) {
  const applyPreset = (preset: DateRangePreset) => {
    if (preset === "custom") {
      onChange({ ...value, preset: "custom" });
      return;
    }
    onChange(createDateRangeFromPreset(preset));
  };

  const applyCustomDate = (field: "from" | "to", raw: string) => {
    if (!raw) return;
    const next = new Date(raw);
    if (field === "from") {
      next.setHours(0, 0, 0, 0);
    } else {
      next.setHours(23, 59, 59, 999);
    }
    onChange({
      preset: "custom",
      from: field === "from" ? next.toISOString() : value.from,
      to: field === "to" ? next.toISOString() : value.to,
    });
  };

  return (
    <div
      className={cn(
        "inline-flex flex-wrap items-center gap-1 rounded-xl border border-slate-200/80 bg-slate-50/80 p-1 dark:border-slate-600 dark:bg-brand-900/40",
        className
      )}
      aria-label="Date range picker"
    >
      {DATE_RANGE_PRESETS.map((preset) => (
        <button
          key={preset.id}
          type="button"
          onClick={() => applyPreset(preset.id)}
          className={cn(
            "rounded-lg font-medium transition-all duration-200",
            compact ? "px-2 py-1 text-[11px]" : "px-2.5 py-1.5 text-xs",
            value.preset === preset.id
              ? "bg-white text-brand-700 shadow-sm dark:bg-brand-800 dark:text-white"
              : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
          )}
          aria-pressed={value.preset === preset.id}
          aria-label={`Date range preset: ${preset.label}`}
        >
          {preset.label}
        </button>
      ))}
      {value.preset === "custom" && (
        <div className="flex items-center gap-1 px-1">
          <input
            type="date"
            aria-label="Start date"
            value={toDateInputValue(value.from)}
            className="rounded-lg border-0 bg-white px-2 py-1 text-xs shadow-sm dark:bg-brand-800"
            onChange={(e) => applyCustomDate("from", e.target.value)}
          />
          <span className="text-xs text-slate-400">–</span>
          <input
            type="date"
            aria-label="End date"
            value={toDateInputValue(value.to)}
            className="rounded-lg border-0 bg-white px-2 py-1 text-xs shadow-sm dark:bg-brand-800"
            onChange={(e) => applyCustomDate("to", e.target.value)}
          />
        </div>
      )}
    </div>
  );
}
