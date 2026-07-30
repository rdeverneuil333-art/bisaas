"use client";

import { useMemo } from "react";
import { useLocalStorage } from "@/hooks/useLocalStorage";
import { useRealtimeMetricAlerts } from "@/hooks/useRealtimeMetricAlerts";
import { useAuthStore } from "@/stores/authStore";
import type { LiveMetrics } from "@/stores/realtimeStore";
import { REALTIME_THRESHOLD_METRIC_DEFINITIONS } from "@/lib/realtimeMetricDefinitions";
import {
  normalizeThresholdConfig,
  thresholdStorageKey,
  type MetricThresholdConfig,
} from "@/lib/realtimeMetricAlerts";

export function useRealtimeThresholdConfig(liveMetrics: LiveMetrics) {
  const userId = useAuthStore((s) => s.user?.user_id);
  const [storedThresholds, setStoredThresholds] = useLocalStorage<MetricThresholdConfig>(
    thresholdStorageKey(userId),
    {}
  );

  const thresholdConfig = useMemo(
    () => normalizeThresholdConfig(storedThresholds),
    [storedThresholds]
  );

  const { tierColors } = useRealtimeMetricAlerts(
    liveMetrics,
    thresholdConfig,
    REALTIME_THRESHOLD_METRIC_DEFINITIONS
  );

  return {
    thresholdConfig,
    setThresholdConfig: setStoredThresholds,
    tierColors,
  };
}
