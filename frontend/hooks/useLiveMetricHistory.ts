"use client";

import { useEffect, useState } from "react";
import type { LiveLinePoint } from "@/components/charts/live-line-chart";
import { useRealtimeStore } from "@/stores/realtimeStore";

type Options = {
  windowSeconds?: number;
  sampleIntervalMs?: number;
};

export function useLiveMetricHistory(metricKey: string, options: Options = {}) {
  const { windowSeconds = 120, sampleIntervalMs = 2000 } = options;
  const rawValue = useRealtimeStore((state) => state.liveMetrics[metricKey]);
  const snapshotAt = useRealtimeStore((state) => state.snapshotAt);
  const [history, setHistory] = useState<LiveLinePoint[]>([]);

  useEffect(() => {
    const numeric =
      rawValue == null || rawValue === "" ? null : Number(rawValue);
    if (numeric == null || Number.isNaN(numeric)) {
      return;
    }

    const now = Date.now() / 1000;
    setHistory((prev) => {
      const last = prev.at(-1);
      let next: LiveLinePoint[];
      if (last && now - last.time < sampleIntervalMs / 1000) {
        next = [...prev.slice(0, -1), { time: now, value: numeric }];
      } else {
        next = [...prev, { time: now, value: numeric }];
      }
      const cutoff = now - windowSeconds;
      return next.filter((point) => point.time >= cutoff);
    });
  }, [rawValue, snapshotAt, windowSeconds, sampleIntervalMs]);

  const value =
    rawValue == null || rawValue === "" || Number.isNaN(Number(rawValue))
      ? 0
      : Number(rawValue);

  return { history, value };
}
