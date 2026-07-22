"use client";

import { cn, formatDuration } from "@/lib/utils";
import { GlassCard } from "@/components/ui/GlassCard";
import type { LiveInteraction } from "@/stores/realtimeStore";

const STATUS_STYLE: Record<LiveInteraction["status"], string> = {
  Completed: "bg-good/15 text-good border-good/30",
  "In Progress": "bg-brand-100 text-brand-700 border-brand-200 dark:bg-brand-900/40 dark:text-brand-300",
  Abandoned: "bg-critical/15 text-critical border-critical/30",
};

type Props = {
  feed: LiveInteraction[];
  totalToday: number;
  paused: boolean;
  onPauseChange: (paused: boolean) => void;
  hideHeader?: boolean;
};

export function LiveCallActivityPanel({
  feed,
  totalToday,
  paused,
  onPauseChange,
  hideHeader,
}: Props) {
  return (
    <GlassCard padding={false} className="overflow-hidden shadow-sm">
      {!hideHeader ? (
        <div className="flex items-center justify-between border-b bg-slate-50 px-4 py-2 dark:bg-slate-800/50">
          <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-100">Current Call Activity</h3>
          {feed.length > 0 ? (
            <span className="text-xs text-slate-500">
              Latest {feed.length} of {totalToday} today
            </span>
          ) : null}
        </div>
      ) : feed.length > 0 ? (
        <div className="border-b bg-slate-50 px-4 py-2 text-right text-xs text-slate-500 dark:bg-slate-800/50">
          Latest {feed.length} of {totalToday} today
        </div>
      ) : null}
      {feed.length === 0 ? (
        <p className="p-6 text-center text-sm text-slate-500">Waiting for live calls…</p>
      ) : (
        <div
          className="max-h-80 overflow-y-auto"
          onMouseEnter={() => onPauseChange(true)}
          onMouseLeave={() => onPauseChange(false)}
          aria-live={paused ? "off" : "polite"}
        >
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500 dark:bg-slate-800">
              <tr>
                <th className="px-3 py-2">State</th>
                <th className="px-3 py-2">Started</th>
                <th className="px-3 py-2">Agent</th>
                <th className="px-3 py-2">Queue</th>
                <th className="px-3 py-2">Duration</th>
              </tr>
            </thead>
            <tbody>
              {feed.map((row) => (
                <tr key={row.id} className="border-t border-slate-100 dark:border-slate-800">
                  <td className="px-3 py-2">
                    <span
                      className={cn(
                        "inline-flex rounded-full border px-2 py-0.5 text-xs font-medium",
                        STATUS_STYLE[row.status]
                      )}
                    >
                      {row.status}
                    </span>
                  </td>
                  <td className="px-3 py-2 font-mono text-xs">{row.time}</td>
                  <td className="px-3 py-2">{row.agent_name}</td>
                  <td className="px-3 py-2 text-slate-500">{row.queue}</td>
                  <td className="px-3 py-2">{formatDuration(row.duration_seconds)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </GlassCard>
  );
}
