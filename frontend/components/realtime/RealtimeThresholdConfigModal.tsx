"use client";

import { X } from "lucide-react";
import { MetricThresholdPanel } from "@/components/realtime/MetricThresholdPanel";
import { REALTIME_METRIC_DEFINITIONS } from "@/lib/realtimeMetricDefinitions";
import type { MetricThresholdConfig } from "@/lib/realtimeMetricAlerts";

type Props = {
  open: boolean;
  onClose: () => void;
  config: MetricThresholdConfig;
  onChange: (config: MetricThresholdConfig) => void;
  title?: string;
};

export function RealtimeThresholdConfigModal({
  open,
  onClose,
  config,
  onChange,
  title = "Configure Thresholds",
}: Props) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/30" onClick={onClose}>
      <div
        className="h-full w-full max-w-md overflow-y-auto bg-white p-6 shadow-xl dark:bg-slate-900"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-labelledby="configure-thresholds-title"
      >
        <div className="flex items-center justify-between">
          <h2 id="configure-thresholds-title" className="text-lg font-semibold">
            {title}
          </h2>
          <button type="button" onClick={onClose} aria-label="Close">
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="mt-6">
          <MetricThresholdPanel
            definitions={REALTIME_METRIC_DEFINITIONS}
            config={config}
            onChange={onChange}
          />
        </div>
      </div>
    </div>
  );
}
