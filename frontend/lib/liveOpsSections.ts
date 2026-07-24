import {
  REALTIME_METRIC_DEFINITIONS,
  type RealtimeMetricDefinition,
} from "@/lib/realtimeMetricDefinitions";

export type LiveOpsSectionId = "agents" | "inbound" | "performance" | "call_activity";

export type LiveOpsSectionConfig = {
  id: LiveOpsSectionId;
  title: string;
  subtitle: string;
  groups: string[];
};

export const LIVE_OPS_SECTIONS: LiveOpsSectionConfig[] = [
  {
    id: "agents",
    title: "Agents Right Now",
    subtitle: "Live agent pool and presence",
    groups: ["Agents"],
  },
  {
    id: "inbound",
    title: "Inbound Right Now",
    subtitle: "Current inbound demand and queue breakdown",
    groups: ["Volume"],
  },
  {
    id: "performance",
    title: "Performance Today",
    subtitle: "Abandonment, speed, and service level",
    groups: ["Abandonment", "Speed and Efficiency", "Service Level"],
  },
  {
    id: "call_activity",
    title: "Current Call Activity",
    subtitle: "Latest interactions today",
    groups: [],
  },
];

export const DEFAULT_SECTION_VISIBILITY: Record<LiveOpsSectionId, boolean> = {
  agents: true,
  inbound: true,
  performance: true,
  call_activity: true,
};

export function metricsForLiveOpsSection(sectionId: LiveOpsSectionId): RealtimeMetricDefinition[] {
  const section = LIVE_OPS_SECTIONS.find((s) => s.id === sectionId);
  if (!section || section.groups.length === 0) return [];
  const groups = new Set(section.groups);
  return REALTIME_METRIC_DEFINITIONS.filter((metric) => groups.has(metric.group));
}

export function metricKeysForLiveOpsSection(sectionId: LiveOpsSectionId): string[] {
  return metricsForLiveOpsSection(sectionId).map((metric) => metric.key);
}

export function liveOpsSectionForMetricKey(key: string): LiveOpsSectionId | null {
  const metric = REALTIME_METRIC_DEFINITIONS.find((m) => m.key === key);
  if (!metric) return null;
  const section = LIVE_OPS_SECTIONS.find((s) => s.groups.includes(metric.group));
  return section?.id ?? null;
}
