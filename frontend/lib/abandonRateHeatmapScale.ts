/** Fixed abandon-rate bands for queue performance heatmaps. */
export const ABANDON_RATE_HEATMAP_COLORS = [
  "#22c55e", // Green — 0–3%
  "#a3e635", // Light green / yellow-green — 3–5%
  "#facc15", // Yellow — 5–8%
  "#f97316", // Orange — 8–10%
  "#dc2626", // Red — above 10%
] as const;

/** Maps abandon rate (%) to heatmap legend level 0–4. */
export function getAbandonRateHeatmapLevel(value: number): number {
  if (value <= 3) {
    return 0;
  }
  if (value <= 5) {
    return 1;
  }
  if (value <= 8) {
    return 2;
  }
  if (value <= 10) {
    return 3;
  }
  return 4;
}

export const ABANDON_RATE_HEATMAP_BANDS = [
  "0–3%",
  "3–5%",
  "5–8%",
  "8–10%",
  ">10%",
] as const;
