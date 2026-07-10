"use client";

import { useMemo } from "react";
import type { LiveMetrics } from "@/stores/realtimeStore";
import {
  evaluateLiveMetricTiers,
  type MetricThresholdConfig,
} from "@/lib/realtimeMetricAlerts";

type MetricDef = { key: string; label: string };

export function useRealtimeMetricAlerts(
  liveMetrics: LiveMetrics,
  thresholds: MetricThresholdConfig,
  definitions: MetricDef[]
) {
  const tierColors = useMemo(
    () => evaluateLiveMetricTiers(liveMetrics, thresholds, definitions),
    [liveMetrics, thresholds, definitions]
  );

  return { tierColors };
}
