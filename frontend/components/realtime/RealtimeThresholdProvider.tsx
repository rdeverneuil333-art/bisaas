"use client";

import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { RealtimeThresholdConfigModal } from "@/components/realtime/RealtimeThresholdConfigModal";
import { useRealtimeThresholdConfig } from "@/hooks/useRealtimeThresholdConfig";
import { useRealtimeStore } from "@/stores/realtimeStore";
import {
  resolveMetricTierColor,
  tierValueClassDark,
  type TierColor,
} from "@/lib/realtimeMetricAlerts";

type RealtimeThresholdContextValue = {
  tierColors: Record<string, TierColor>;
  tierClassForMetric: (metricKey: string, fallback?: string) => string | undefined;
  openThresholdConfig: () => void;
};

const RealtimeThresholdContext = createContext<RealtimeThresholdContextValue | null>(null);

export function useRealtimeThresholds() {
  return useContext(RealtimeThresholdContext);
}

export function RealtimeThresholdProvider({
  children,
  modalTitle,
}: {
  children: ReactNode;
  modalTitle?: string;
}) {
  const liveMetrics = useRealtimeStore((s) => s.liveMetrics);
  const { thresholdConfig, setThresholdConfig, tierColors } = useRealtimeThresholdConfig(liveMetrics);
  const [configOpen, setConfigOpen] = useState(false);

  const value = useMemo<RealtimeThresholdContextValue>(
    () => ({
      tierColors,
      tierClassForMetric: (metricKey, fallback) => {
        const color = resolveMetricTierColor(tierColors, metricKey);
        return tierValueClassDark(color) ?? fallback;
      },
      openThresholdConfig: () => setConfigOpen(true),
    }),
    [tierColors]
  );

  return (
    <RealtimeThresholdContext.Provider value={value}>
      {children}
      <RealtimeThresholdConfigModal
        open={configOpen}
        onClose={() => setConfigOpen(false)}
        config={thresholdConfig}
        onChange={setThresholdConfig}
        title={modalTitle}
      />
    </RealtimeThresholdContext.Provider>
  );
}
