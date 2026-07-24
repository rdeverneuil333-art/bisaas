"use client";

import { Activity, Eye, Palette } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/Button";

type Props = {
  connectionStatus: "connected" | "reconnecting" | "offline";
  lastUpdated: string | null;
  onConfigureVisibility: () => void;
  onConfigureThresholds: () => void;
  className?: string;
};

const STATUS = {
  connected: { dot: "bg-good shadow-[0_0_8px_rgba(16,185,129,0.5)]", label: "Live" },
  reconnecting: { dot: "bg-warn animate-pulse", label: "Reconnecting" },
  offline: { dot: "bg-critical", label: "Offline" },
};

export function LiveOpsHeader({
  connectionStatus,
  lastUpdated,
  onConfigureVisibility,
  onConfigureThresholds,
  className,
}: Props) {
  const status = STATUS[connectionStatus];

  return (
    <header
      className={cn(
        "sticky top-0 z-30 overflow-hidden rounded-2xl border border-brand-700/30 bg-gradient-to-r from-brand-950 via-brand-800 to-brand-700 px-5 py-5 text-white shadow-card sm:px-6",
        className
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-white/10 ring-1 ring-white/10">
            <Activity className="h-5 w-5 text-accent" />
          </div>
          <div>
            <h1 className="font-display text-lg font-semibold tracking-tight sm:text-xl">Live Operations</h1>
            <p className="text-xs text-slate-300">Real-time inbound contact centre command view</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          {lastUpdated ? (
            <span className="rounded-lg bg-white/5 px-3 py-1.5 text-xs text-slate-300">
              Updated{" "}
              <span className="font-mono font-medium text-white">
                {new Date(lastUpdated).toLocaleTimeString([], {
                  hour: "2-digit",
                  minute: "2-digit",
                  second: "2-digit",
                })}
              </span>
            </span>
          ) : null}
          <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium uppercase tracking-wide">
            <span className={cn("h-2 w-2 rounded-full", status.dot)} />
            {status.label}
          </span>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onConfigureVisibility}
            className="border-white/20 bg-white/10 text-white hover:bg-white/20"
          >
            <Eye className="h-4 w-4" />
            Visibility
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onConfigureThresholds}
            className="border-white/20 bg-white/10 text-white hover:bg-white/20"
          >
            <Palette className="h-4 w-4" />
            Thresholds
          </Button>
        </div>
      </div>
    </header>
  );
}
