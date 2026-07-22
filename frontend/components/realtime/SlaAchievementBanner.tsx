"use client";

import { cn } from "@/lib/utils";
import { GlassCard } from "@/components/ui/GlassCard";

export type SlaBands = {
  met: { count: number; percent: number };
  borderline: { count: number; percent: number };
  missed: { count: number; percent: number };
  target_seconds: number;
  target_percent: number;
  borderline_cap_seconds?: number;
};

type Props = {
  bands: SlaBands;
  serviceLevel: number;
  targetPercent: number;
};

export function SlaAchievementBanner({ bands, serviceLevel, targetPercent }: Props) {
  const metOk = serviceLevel >= targetPercent;

  return (
    <GlassCard padding={false} className="overflow-hidden shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b bg-slate-50 px-4 py-2 dark:bg-slate-800/50">
        <span className="text-sm font-semibold text-slate-800 dark:text-slate-100">SLA Achievement Today</span>
        <span
          className={cn(
            "text-sm font-bold",
            metOk ? "text-good" : serviceLevel >= targetPercent - 5 ? "text-warn" : "text-critical"
          )}
        >
          {serviceLevel.toFixed(1)}% live service level
        </span>
      </div>
      <div className="grid grid-cols-1 divide-y sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        <BandCell
          label="Met"
          sublabel={`≤ ${bands.target_seconds}s`}
          count={bands.met.count}
          percent={bands.met.percent}
          tone="good"
        />
        <BandCell
          label="Borderline"
          sublabel={`${bands.target_seconds + 1}–${bands.borderline_cap_seconds ?? bands.target_seconds + 10}s`}
          count={bands.borderline.count}
          percent={bands.borderline.percent}
          tone="warn"
        />
        <BandCell
          label="Missed"
          sublabel={`> ${bands.borderline_cap_seconds ?? bands.target_seconds + 10}s`}
          count={bands.missed.count}
          percent={bands.missed.percent}
          tone="critical"
        />
      </div>
      <div className="flex h-2 w-full">
        <div className="bg-good" style={{ width: `${bands.met.percent}%` }} />
        <div className="bg-warn" style={{ width: `${bands.borderline.percent}%` }} />
        <div className="bg-critical" style={{ width: `${bands.missed.percent}%` }} />
      </div>
    </GlassCard>
  );
}

function BandCell({
  label,
  sublabel,
  count,
  percent,
  tone,
}: {
  label: string;
  sublabel: string;
  count: number;
  percent: number;
  tone: "good" | "warn" | "critical";
}) {
  const toneText = {
    good: "text-good",
    warn: "text-warn",
    critical: "text-critical",
  }[tone];

  return (
    <div className="px-4 py-3 text-center sm:text-left">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="text-[10px] text-slate-400">{sublabel}</p>
      <p className={cn("mt-1 text-2xl font-bold", toneText)}>{percent.toFixed(1)}%</p>
      <p className="text-xs text-slate-500">{count.toLocaleString()} calls</p>
    </div>
  );
}
