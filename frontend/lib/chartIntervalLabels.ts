/** Pick trend bucket size from selected date range. */
export function volumeIntervalForRange(from: string, to: string): "30min" | "hour" | "day" {
  const spanMs = Math.max(0, new Date(to).getTime() - new Date(from).getTime());
  const days = spanMs / (24 * 60 * 60 * 1000);
  if (days <= 2) return "30min";
  if (days <= 14) return "hour";
  return "day";
}

/** X-axis label for interval charts — includes date when range spans multiple days. */
export function formatVolumeIntervalLabel(
  timestamp: string,
  rangeFrom: string,
  rangeTo: string,
  interval: "30min" | "hour" | "day"
): string {
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return timestamp;

  if (interval === "day") {
    return date.toLocaleDateString([], { month: "short", day: "numeric" });
  }

  const spanMs = Math.max(0, new Date(rangeTo).getTime() - new Date(rangeFrom).getTime());
  const days = spanMs / (24 * 60 * 60 * 1000);

  if (days <= 1.5) {
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Sensible cap for x-axis labels on dense interval charts. */
export function volumeChartMaxLabels(categoryCount: number): number {
  if (categoryCount <= 12) return categoryCount;
  if (categoryCount <= 24) return 12;
  if (categoryCount <= 48) return 16;
  return 20;
}

export function volumeChartHeight(categoryCount: number): number {
  if (categoryCount > 40) return 360;
  if (categoryCount > 24) return 320;
  return 280;
}
