"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { LiveOpsHeader } from "@/components/realtime/LiveOpsHeader";
import { useServiceLevelMethod } from "@/hooks/useServiceLevelMethod";
import { ServiceLevelMethodSelect } from "@/components/metrics/ServiceLevelMethodSelect";
import { liveServiceLevel, rowServiceLevel } from "@/lib/serviceLevel";
import { LiveOpsSection } from "@/components/realtime/LiveOpsSection";
import { SlaAchievementBanner } from "@/components/realtime/SlaAchievementBanner";
import { AgentPresenceTable } from "@/components/realtime/AgentPresenceTable";
import { LiveCallActivityPanel } from "@/components/realtime/LiveCallActivityPanel";
import { TeamQueueStackedChart } from "@/components/realtime/TeamQueueStackedChart";
import { LiveStreamMetricChart } from "@/components/realtime/LiveStreamMetricChart";
import { HourlyVolumeChart } from "@/components/realtime/HourlyVolumeChart";
import { HoursBreakdownPanel } from "@/components/realtime/HoursBreakdownPanel";
import { MetricThresholdPanel } from "@/components/realtime/MetricThresholdPanel";
import { LiveOpsVisibilityPanel } from "@/components/realtime/LiveOpsVisibilityPanel";
import { GlassCard } from "@/components/ui/GlassCard";
import { Modal } from "@/components/ui/Modal";
import { useRealtimeDashboard } from "@/hooks/useRealtimeDashboard";
import { useRealtimeMetricAlerts } from "@/hooks/useRealtimeMetricAlerts";
import { useLocalStorage } from "@/hooks/useLocalStorage";
import { useRealtimeStore } from "@/stores/realtimeStore";
import { useUiStore } from "@/stores/uiStore";
import { useAuthStore } from "@/stores/authStore";
import {
  LiveMetricTile,
} from "@/components/realtime/LiveMetricTile";
import type { MetricDisplayFormat } from "@/components/realtime/AnimatedMetricValue";
import { LiveMetricGrid, reorderKeys } from "@/components/realtime/LiveMetricGrid";
import {
  RealtimeSlaSettingsForm,
  type RealtimeSlaSettings,
} from "@/components/realtime/RealtimeSlaSettingsForm";
import { apiClient } from "@/services/apiClient";
import { cn } from "@/lib/utils";
import { mapKpisToLiveMetrics, type SnapshotKpis } from "@/lib/realtimeKpis";
import type { HoursBreakdown, SlaBands } from "@/stores/realtimeStore";
import { REALTIME_METRIC_DEFINITIONS, REALTIME_THRESHOLD_METRIC_DEFINITIONS } from "@/lib/realtimeMetricDefinitions";
import {
  DEFAULT_SECTION_VISIBILITY,
  DEFAULT_SECTION_ORDER,
  LIVE_OPS_SECTIONS,
  mergeSectionOrder,
  metricKeysForLiveOpsSection,
  moveSectionInOrder,
  sectionOrderStorageKey,
  type LiveOpsSectionId,
} from "@/lib/liveOpsSections";
import {
  normalizeThresholdConfig,
  thresholdStorageKey,
  tierValueClass,
  type MetricThresholdConfig,
} from "@/lib/realtimeMetricAlerts";

const VISIBILITY_KEY = "ccpulse_live_metric_visibility";
const SECTION_VISIBILITY_KEY = "ccpulse_live_section_visibility";
const ORDER_KEY = "ccpulse_live_metric_order";

const METRIC_DEFINITIONS = REALTIME_METRIC_DEFINITIONS;

const AGENT_TOOLTIP =
  "Approximated from recent interaction data. Accurate agent state requires a live CCaaS connector.";

const DEFAULT_ORDER = METRIC_DEFINITIONS.map((m) => m.key);

const DEFAULT_VISIBILITY = Object.fromEntries(
  METRIC_DEFINITIONS.map((m) => [m.key, true])
) as Record<string, boolean>;

const DEFAULT_HOURS_BREAKDOWN: HoursBreakdown = {
  business_hours: 0,
  outside_hours: 0,
  weekend: 0,
  business_hours_pct: 0,
  outside_hours_pct: 0,
  weekend_pct: 0,
  business_hours_start: 9,
  business_hours_end: 17,
};

function orderedMetricsForSection(orderedKeys: string[], sectionId: LiveOpsSectionId) {
  const sectionKeys = new Set(metricKeysForLiveOpsSection(sectionId));
  return orderedKeys.filter((key) => sectionKeys.has(key));
}

function mergeMetricOrder(stored: string[]): string[] {
  const known = new Set(DEFAULT_ORDER);
  const cleaned = stored.filter((k) => known.has(k));
  return [...cleaned, ...DEFAULT_ORDER.filter((k) => !cleaned.includes(k))];
}

function metricNumber(value: number | string | null | undefined): number | null {
  if (value == null || value === "") return null;
  const n = Number(value);
  return Number.isNaN(n) ? null : n;
}

export default function LiveOperationsPage() {
  useRealtimeDashboard();
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const liveMetrics = useRealtimeStore((s) => s.liveMetrics);
  const connectionStatus = useRealtimeStore((s) => s.connectionStatus);
  const queueStatuses = useRealtimeStore((s) => s.queueStatuses);
  const liveFeed = useRealtimeStore((s) => s.liveFeed);
  const agentsPresence = useRealtimeStore((s) => s.agentsPresence);
  const teamQueueBreakdown = useRealtimeStore((s) => s.teamQueueBreakdown);
  const hourlyVolume = useRealtimeStore((s) => s.hourlyVolume);
  const hoursBreakdown = useRealtimeStore((s) => s.hoursBreakdown);
  const slaBands = useRealtimeStore((s) => s.slaBands);
  const snapshotAt = useRealtimeStore((s) => s.snapshotAt);
  const setLiveMetrics = useRealtimeStore((s) => s.setLiveMetrics);
  const userId = useAuthStore((s) => s.user?.user_id);
  const userRole = useAuthStore((s) => s.user?.role);
  const isAdmin = userRole === "admin";

  const [paused, setPaused] = useState(false);
  const [configPanel, setConfigPanel] = useState<"visibility" | "thresholds" | null>(null);
  const [slaModalOpen, setSlaModalOpen] = useState(false);
  const [savingSla, setSavingSla] = useState(false);
  const [storedVisibility, setStoredVisibility] = useLocalStorage<Record<string, boolean>>(
    VISIBILITY_KEY,
    DEFAULT_VISIBILITY
  );
  const [storedSectionVisibility, setStoredSectionVisibility] = useLocalStorage<
    Record<LiveOpsSectionId, boolean>
  >(SECTION_VISIBILITY_KEY, DEFAULT_SECTION_VISIBILITY);
  const [storedOrder, setStoredOrder] = useLocalStorage<string[]>(ORDER_KEY, DEFAULT_ORDER);
  const [storedSectionOrder, setStoredSectionOrder] = useLocalStorage<LiveOpsSectionId[]>(
    sectionOrderStorageKey(userId),
    DEFAULT_SECTION_ORDER
  );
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

  const visibility = useMemo(
    () => ({ ...DEFAULT_VISIBILITY, ...storedVisibility }),
    [storedVisibility]
  );

  const sectionVisibility = useMemo(
    () => ({ ...DEFAULT_SECTION_VISIBILITY, ...storedSectionVisibility }),
    [storedSectionVisibility]
  );

  const metricOrder = useMemo(() => mergeMetricOrder(storedOrder), [storedOrder]);

  const sectionOrder = useMemo(() => mergeSectionOrder(storedSectionOrder), [storedSectionOrder]);

  const orderedVisibleSections = useMemo(
    () => sectionOrder.filter((sectionId) => sectionVisibility[sectionId] ?? true),
    [sectionOrder, sectionVisibility]
  );

  const orderedVisibleMetrics = useMemo(
    () => metricOrder.filter((key) => visibility[key]),
    [metricOrder, visibility]
  );

  const handleMetricReorder = useCallback(
    (fromKey: string, toKey: string) => {
      setStoredOrder((prev) => {
        const merged = mergeMetricOrder(prev);
        const next = reorderKeys(merged, fromKey, toKey);
        return next;
      });
    },
    [setStoredOrder]
  );

  const handleMoveSection = useCallback(
    (sectionId: LiveOpsSectionId, direction: "up" | "down") => {
      setStoredSectionOrder((prev) =>
        moveSectionInOrder(mergeSectionOrder(prev), sectionId, direction)
      );
    },
    [setStoredSectionOrder]
  );

  const slaTargetPercent = metricNumber(liveMetrics.realtime_sla_percent) ?? 80;
  const slaTargetSeconds = metricNumber(liveMetrics.realtime_sla_seconds) ?? 20;
  const shortAbandonThreshold = metricNumber(liveMetrics.short_abandon_threshold) ?? 10;
  const { method: slMethod, option: slOption } = useServiceLevelMethod();
  const serviceLevel = liveServiceLevel(liveMetrics, "service_level_realtime", slMethod);
  const trueAbandonRate = metricNumber(liveMetrics.true_abandon_rate) ?? 0;
  const maxAbandonWait = liveMetrics.max_abandon_wait;

  const { data: adminSlaSettings } = useQuery({
    queryKey: ["realtime-sla-settings"],
    queryFn: async () => {
      const { data } = await apiClient.get<RealtimeSlaSettings>("/admin/tenant/realtime-settings");
      return data;
    },
    enabled: isAdmin,
  });

  const slaFormInitial: RealtimeSlaSettings = {
    realtime_sla_percent: adminSlaSettings?.realtime_sla_percent ?? slaTargetPercent,
    realtime_sla_seconds: adminSlaSettings?.realtime_sla_seconds ?? slaTargetSeconds,
    short_abandon_seconds: adminSlaSettings?.short_abandon_seconds ?? shortAbandonThreshold,
    service_level_method: adminSlaSettings?.service_level_method,
  };

  useEffect(() => setPageTitle("Live Operations"), [setPageTitle]);

  const toggleVisibility = (key: string) => {
    setStoredVisibility((prev) => ({
      ...prev,
      ...DEFAULT_VISIBILITY,
      ...prev,
      [key]: !(prev[key] ?? true),
    }));
  };

  const toggleSectionVisibility = (sectionId: LiveOpsSectionId) => {
    setStoredSectionVisibility((prev) => ({
      ...DEFAULT_SECTION_VISIBILITY,
      ...prev,
      [sectionId]: !(prev[sectionId] ?? true),
    }));
  };

  const selectAllVisibility = () => {
    setStoredSectionVisibility({ ...DEFAULT_SECTION_VISIBILITY });
    setStoredVisibility((prev) => {
      const next = { ...DEFAULT_VISIBILITY, ...prev };
      for (const metric of METRIC_DEFINITIONS) {
        next[metric.key] = true;
      }
      return next;
    });
  };

  const unselectAllVisibility = () => {
    setStoredSectionVisibility(
      Object.fromEntries(LIVE_OPS_SECTIONS.map((section) => [section.id, false])) as Record<
        LiveOpsSectionId,
        boolean
      >
    );
    setStoredVisibility((prev) => {
      const next = { ...DEFAULT_VISIBILITY, ...prev };
      for (const metric of METRIC_DEFINITIONS) {
        next[metric.key] = false;
      }
      return next;
    });
  };

  const queryClient = useQueryClient();
  const saveSlaSettings = useCallback(
    async (values: RealtimeSlaSettings) => {
      setSavingSla(true);
      try {
        await apiClient.put("/admin/tenant/realtime-settings", values);
        const { data } = await apiClient.get<{ kpis?: SnapshotKpis }>("/metrics/realtime?rebuild=true");
        if (data.kpis) {
          setLiveMetrics(mapKpisToLiveMetrics(data.kpis));
        }
        await queryClient.invalidateQueries({ queryKey: ["service-level-methods"] });
        toast.success("Real-time SLA settings updated.");
        setSlaModalOpen(false);
      } catch (e) {
        toast.error(e instanceof Error ? e.message : "Could not save SLA settings.");
      } finally {
        setSavingSla(false);
      }
    },
    [setLiveMetrics, queryClient]
  );

  const tileTierProps = (key: string) => ({
    tierColor: tierColors[key] ?? null,
    valueClassName: tierValueClass(tierColors[key]),
  });

  const renderMetric = (key: string) => {
    if (!visibility[key]) return null;

    const tile = (
      metricKey: string,
      title: string,
      value: number | null,
      format: MetricDisplayFormat = "count",
      extra?: {
        showDashWhenEmpty?: boolean;
        subtitle?: string;
        tooltip?: string;
      }
    ) => (
      <LiveMetricTile
        key={metricKey}
        title={title}
        value={value}
        format={format}
        showDashWhenEmpty={extra?.showDashWhenEmpty}
        subtitle={extra?.subtitle}
        tooltip={extra?.tooltip}
        tierColor={tileTierProps(metricKey).tierColor}
        valueClassName={tileTierProps(metricKey).valueClassName}
      />
    );

    switch (key) {
      case "calls_offered":
        return tile(key, "Calls Offered", metricNumber(liveMetrics.calls_offered));
      case "calls_answered":
        return tile(key, "Calls Answered", metricNumber(liveMetrics.calls_answered));
      case "calls_active":
        return tile(key, "Active Calls", metricNumber(liveMetrics.calls_active));
      case "queued_now":
        return tile(key, "Waiting", metricNumber(liveMetrics.queued_now));
      case "calls_today":
        return tile(key, "All Today", metricNumber(liveMetrics.calls_today));
      case "calls_abandoned":
        return tile(key, "Calls Abandoned", metricNumber(liveMetrics.calls_abandoned));
      case "true_abandon_rate":
        return tile(key, "True Abandon Rate", trueAbandonRate, "percent", {
          subtitle: "Live: excludes short abandons from denominator",
        });
      case "true_abandoned":
        return tile(key, "True Abandoned", metricNumber(liveMetrics.true_abandoned));
      case "short_abandoned":
        return tile(key, "Short Abandoned", metricNumber(liveMetrics.short_abandoned));
      case "abandon_rate_today":
        return tile(
          key,
          "Abandon Rate (Historical)",
          metricNumber(liveMetrics.abandon_rate_today),
          "percent",
          { subtitle: "Inbound abandons over threshold / (offered - short abandons)" }
        );
      case "max_abandon_wait":
        return tile(
          key,
          "Max Abandon Wait",
          maxAbandonWait == null ? null : Number(maxAbandonWait),
          "duration",
          { showDashWhenEmpty: true }
        );
      case "avg_handle_time_today":
        return tile(
          key,
          "Avg Handle Time",
          metricNumber(liveMetrics.avg_handle_time_today),
          "duration"
        );
      case "avg_speed_of_answer":
        return tile(
          key,
          "Avg Speed of Answer",
          metricNumber(liveMetrics.avg_speed_of_answer),
          "seconds"
        );
      case "service_level_realtime":
        return tile(key, "Service Level (Live)", serviceLevel, "percent", {
          subtitle: `Target: ${slaTargetPercent}% in ${slaTargetSeconds}s · ${slOption.label}`,
        });
      case "answered_within_service_level":
        return tile(
          key,
          "Answered Within Service Level",
          metricNumber(liveMetrics.answered_within_service_level),
          "count",
          { subtitle: `Inbound answered within ${slaTargetSeconds}s` }
        );
      case "sla_today":
        return tile(key, "SLA Today (Historical)", liveServiceLevel(liveMetrics, "sla_today", slMethod), "percent", {
          subtitle: `Per-queue targets · ${slOption.label}`,
        });
      case "agents_enabled":
        return tile(key, "Enabled", metricNumber(liveMetrics.agents_enabled));
      case "agents_available":
        return tile(key, "Available", metricNumber(liveMetrics.agents_available));
      case "agents_occupied_approx":
        return tile(key, "On Call", metricNumber(liveMetrics.agents_occupied_approx), "count", {
          tooltip: AGENT_TOOLTIP,
        });
      case "agents_in_acw_approx":
        return tile(key, "Unavailable", metricNumber(liveMetrics.agents_in_acw_approx), "count", {
          tooltip: AGENT_TOOLTIP,
        });
      default:
        return null;
    }
  };

  const slaBandsDisplay: SlaBands = slaBands ?? {
    met: { count: 0, percent: 0 },
    borderline: { count: 0, percent: 0 },
    missed: { count: 0, percent: 0 },
    target_seconds: slaTargetSeconds,
    target_percent: slaTargetPercent,
  };

  const agentSectionKeys = orderedMetricsForSection(orderedVisibleMetrics, "agents");
  const inboundSectionKeys = orderedMetricsForSection(orderedVisibleMetrics, "inbound");
  const performanceSectionKeys = orderedMetricsForSection(orderedVisibleMetrics, "performance");

  const renderLiveOpsSection = useCallback(
    (sectionId: LiveOpsSectionId) => {
      switch (sectionId) {
        case "agents":
          return (
            <LiveOpsSection title="Agents Right Now" subtitle="Live agent pool and presence">
              <div className="grid gap-4 xl:grid-cols-2">
                {agentSectionKeys.length > 0 ? (
                  <LiveMetricGrid
                    orderedKeys={agentSectionKeys}
                    onReorder={handleMetricReorder}
                    renderTile={renderMetric}
                  />
                ) : (
                  <p className="text-sm text-slate-500">
                    No agent metrics visible. Use Visibility to enable tiles.
                  </p>
                )}
                <AgentPresenceTable agents={agentsPresence} />
              </div>
            </LiveOpsSection>
          );
        case "inbound":
          return (
            <LiveOpsSection title="Inbound Right Now" subtitle="Current inbound demand and queue breakdown">
              {inboundSectionKeys.length > 0 ? (
                <LiveMetricGrid
                  orderedKeys={inboundSectionKeys}
                  onReorder={handleMetricReorder}
                  renderTile={renderMetric}
                />
              ) : null}
              <div className="mt-4 grid gap-4 lg:grid-cols-2">
                <LiveStreamMetricChart
                  metricKey="queued_now"
                  title="Waiting"
                  subtitle="Live — last 2 minutes"
                  paused={paused}
                />
                <LiveStreamMetricChart
                  metricKey="calls_active"
                  title="Active calls"
                  subtitle="Live — last 2 minutes"
                  stroke="var(--chart-line-secondary)"
                  paused={paused}
                />
              </div>
              <div className="mt-4 grid gap-4 lg:grid-cols-3">
                <div className="lg:col-span-2">
                  <TeamQueueStackedChart data={teamQueueBreakdown} />
                </div>
                <GlassCard glassSize="sm" className="p-3 shadow-sm">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Queue status
                  </p>
                  {queueStatuses.length === 0 ? (
                    <p className="mt-4 text-center text-sm text-slate-500">
                      Waiting for queue snapshot…
                    </p>
                  ) : (
                    <ul className="mt-3 max-h-56 space-y-2 overflow-y-auto text-sm">
                      {queueStatuses.map((q) => {
                        const qSla = rowServiceLevel(q, "sla_pct", slMethod);
                        const queueTargetPercent =
                          q.sla_target_percent ?? slaTargetPercent;
                        return (
                        <li
                          key={q.queue_id}
                          className="rounded-lg border border-slate-100 px-3 py-2 dark:border-slate-800"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium">{q.queue_name}</span>
                            <span
                              className={cn(
                                "text-xs font-semibold",
                                qSla >= queueTargetPercent
                                  ? "text-good"
                                  : qSla >= queueTargetPercent - 10
                                    ? "text-warn"
                                    : "text-critical"
                              )}
                            >
                              {qSla}% SLA
                            </span>
                          </div>
                          <dl className="mt-1 grid grid-cols-2 gap-x-2 gap-y-0.5 text-xs text-slate-500">
                            <div>
                              <dt>Waiting</dt>
                              <dd className="font-medium text-slate-800 dark:text-slate-200">
                                {q.waiting}
                              </dd>
                            </div>
                            <div>
                              <dt>Target</dt>
                              <dd>
                                {q.sla_target_seconds ?? slaTargetSeconds}s / {queueTargetPercent}%
                              </dd>
                            </div>
                            <div>
                              <dt>Longest</dt>
                              <dd>{q.longest_wait_seconds}s</dd>
                            </div>
                            <div>
                              <dt>Short abandon</dt>
                              <dd>{q.short_abandon_seconds ?? shortAbandonThreshold}s</dd>
                            </div>
                            <div>
                              <dt>On call</dt>
                              <dd>{q.agents_on_call}</dd>
                            </div>
                          </dl>
                        </li>
                        );
                      })}
                    </ul>
                  )}
                </GlassCard>
              </div>
              <div className="mt-5 grid gap-4 lg:grid-cols-3">
                <div className="lg:col-span-2">
                  <HourlyVolumeChart data={hourlyVolume} />
                </div>
                <HoursBreakdownPanel data={hoursBreakdown ?? DEFAULT_HOURS_BREAKDOWN} />
              </div>
            </LiveOpsSection>
          );
        case "performance":
          return (
            <LiveOpsSection title="Performance Today" subtitle="Abandonment, speed, and service level">
              {performanceSectionKeys.length > 0 ? (
                <LiveMetricGrid
                  orderedKeys={performanceSectionKeys}
                  onReorder={handleMetricReorder}
                  renderTile={renderMetric}
                />
              ) : (
                <p className="text-sm text-slate-500">No performance metrics visible.</p>
              )}
            </LiveOpsSection>
          );
        case "call_activity":
          return (
            <LiveOpsSection title="Current Call Activity" subtitle="Latest interactions today">
              <LiveCallActivityPanel
                feed={liveFeed}
                totalToday={metricNumber(liveMetrics.calls_today) ?? 0}
                paused={paused}
                onPauseChange={setPaused}
                hideHeader
              />
            </LiveOpsSection>
          );
        default:
          return null;
      }
    },
    [
      agentSectionKeys,
      agentsPresence,
      handleMetricReorder,
      hoursBreakdown,
      hourlyVolume,
      inboundSectionKeys,
      liveFeed,
      liveMetrics.calls_today,
      paused,
      performanceSectionKeys,
      queueStatuses,
      teamQueueBreakdown,
      renderMetric,
      slMethod,
    ]
  );

  return (
    <div className="space-y-5" aria-label="Live operations dashboard">
      <LiveOpsHeader
        connectionStatus={connectionStatus}
        lastUpdated={snapshotAt}
        onConfigureVisibility={() => setConfigPanel("visibility")}
        onConfigureThresholds={() => setConfigPanel("thresholds")}
      />
      <ServiceLevelMethodSelect className="max-w-sm" />

      <SlaAchievementBanner
        bands={slaBandsDisplay}
        serviceLevel={serviceLevel}
        targetPercent={slaTargetPercent}
      />

      <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-slate-50 px-3 py-2 text-xs text-slate-600 dark:bg-slate-800/50 dark:text-slate-300">
        <span>
          SLA target: {slaTargetPercent}% answered within {slaTargetSeconds}s · Short abandon:{" "}
          {shortAbandonThreshold}s
        </span>
        {isAdmin ? (
          <button
            type="button"
            onClick={() => setSlaModalOpen(true)}
            className="font-medium text-brand-600 hover:underline dark:text-brand-400"
          >
            Edit SLA settings
          </button>
        ) : null}
      </div>

      <div className="space-y-5">
        {orderedVisibleSections.map((sectionId) => (
          <div key={sectionId}>{renderLiveOpsSection(sectionId)}</div>
        ))}
      </div>

      <Modal
        open={configPanel !== null}
        onClose={() => setConfigPanel(null)}
        title={configPanel === "visibility" ? "Metric Visibility" : "Threshold Colours"}
        placement="drawer"
        size="md"
      >
        {configPanel === "visibility" ? (
          <LiveOpsVisibilityPanel
            visibility={visibility}
            sectionVisibility={sectionVisibility}
            sectionOrder={sectionOrder}
            onToggleMetric={toggleVisibility}
            onToggleSection={toggleSectionVisibility}
            onMoveSection={handleMoveSection}
            onSelectAll={selectAllVisibility}
            onUnselectAll={unselectAllVisibility}
            metricDefinitions={METRIC_DEFINITIONS}
          />
        ) : (
          <MetricThresholdPanel
            definitions={REALTIME_THRESHOLD_METRIC_DEFINITIONS}
            config={thresholdConfig}
            onChange={setStoredThresholds}
          />
        )}
      </Modal>

      <Modal
        open={slaModalOpen && isAdmin}
        onClose={() => setSlaModalOpen(false)}
        title="Real-Time SLA Settings"
        size="sm"
      >
        <RealtimeSlaSettingsForm
          initial={slaFormInitial}
          saving={savingSla}
          onSave={saveSlaSettings}
        />
      </Modal>
    </div>
  );
}
