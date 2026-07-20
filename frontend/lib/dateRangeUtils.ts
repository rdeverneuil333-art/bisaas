import type { DateRange, DateRangePreset } from "@/stores/uiStore";

export const DATE_RANGE_PRESETS: { id: DateRangePreset; label: string }[] = [
  { id: "today", label: "Today" },
  { id: "yesterday", label: "Yesterday" },
  { id: "last7", label: "7D" },
  { id: "last30", label: "30D" },
  { id: "thisMonth", label: "Month" },
  { id: "custom", label: "Custom" },
];

export function toDateInputValue(iso: string): string {
  const d = new Date(iso);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function rangeForPreset(preset: DateRangePreset): { from: Date; to: Date } {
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

export function createDateRangeFromPreset(preset: DateRangePreset): DateRange {
  if (preset === "custom") {
    const { from, to } = rangeForPreset("last7");
    return { preset: "custom", from: from.toISOString(), to: to.toISOString() };
  }
  const { from, to } = rangeForPreset(preset);
  return { preset, from: from.toISOString(), to: to.toISOString() };
}

function sameCalendarDay(a: Date, b: Date): boolean {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  );
}

export function inferDateRangePreset(fromIso: string, toIso: string): DateRangePreset {
  const from = new Date(fromIso);
  const to = new Date(toIso);
  const presets: DateRangePreset[] = ["today", "yesterday", "last7", "last30", "thisMonth"];
  for (const preset of presets) {
    const expected = rangeForPreset(preset);
    if (sameCalendarDay(from, expected.from) && sameCalendarDay(to, expected.to)) {
      return preset;
    }
  }
  return "custom";
}

export function dateRangeFromReportConfig(dateFrom: string, dateTo: string): DateRange {
  return {
    preset: inferDateRangePreset(dateFrom, dateTo),
    from: dateFrom,
    to: dateTo,
  };
}

export function formatDateRangeLabel(from: string, to: string): string {
  const fromLabel = new Date(from).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  const toLabel = new Date(to).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  return `${fromLabel} – ${toLabel}`;
}
