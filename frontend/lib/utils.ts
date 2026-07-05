import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDuration(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return `${m}m ${s}s`;
}

export function formatPercent(value: number, decimals = 1): string {
  return `${value.toFixed(decimals)}%`;
}

export function formatScore(value: number): string {
  return value.toFixed(2);
}

export function trendLabel(from: Date, to: Date): string {
  return `${from.toLocaleDateString()} – ${to.toLocaleDateString()}`;
}

type TenantTimeFormat = "HH:mm" | "HH:mm:ss" | "dd MMM" | "dd MMM yyyy" | "dd MMM HH:mm";

function tenantTimeFormatOptions(format: TenantTimeFormat): Intl.DateTimeFormatOptions {
  switch (format) {
    case "HH:mm":
      return { hour: "2-digit", minute: "2-digit", hour12: false };
    case "HH:mm:ss":
      return { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false };
    case "dd MMM":
      return { day: "2-digit", month: "short" };
    case "dd MMM yyyy":
      return { day: "2-digit", month: "short", year: "numeric" };
    case "dd MMM HH:mm":
      return { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false };
  }
}

export function formatInTenantTimezone(
  isoString: string,
  timezone: string,
  format: TenantTimeFormat
): string {
  const date = new Date(isoString);
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: timezone,
    ...tenantTimeFormatOptions(format),
  }).format(date);
}
