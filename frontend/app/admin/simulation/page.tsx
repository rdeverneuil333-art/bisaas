"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { AxiosError } from "axios";
import {
  Activity,
  AlertTriangle,
  Loader2,
  Pause,
  PhoneOff,
  Play,
  RotateCcw,
  ThumbsDown,
  TrendingUp,
  UserMinus,
} from "lucide-react";
import { apiClient } from "@/services/apiClient";
import { EmptyState } from "@/components/ui/EmptyState";
import { Card } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Skeleton";
import { isSimulationEnabled } from "@/lib/featureFlags";

type SimulationConfig = {
  speed_multiplier?: number;
  abandon_rate_override?: number | null;
  aht_override_seconds?: number | null;
  active_agents_override?: number | null;
  inject_sla_breach?: boolean;
  inject_spike?: boolean;
  inject_agent_dropout?: number;
  outbound_rate?: number;
};

type SimulationStatus = {
  running: boolean;
  paused?: boolean;
  config: SimulationConfig | null;
  interactions_generated: number;
  started_at: string | null;
  total_agents?: number;
};

type EventButton = {
  id: string;
  label: string;
  description: string;
  icon: typeof TrendingUp;
  payload: { event_type: string; duration_seconds: number; agent_count?: number };
};

const EVENT_BUTTONS: EventButton[] = [
  {
    id: "spike",
    label: "Spike in Volume",
    description: "Triple call volume for 2 minutes",
    icon: TrendingUp,
    payload: { event_type: "spike", duration_seconds: 120 },
  },
  {
    id: "sla_breach",
    label: "SLA Breach",
    description: "Force queue times above SLA target for 3 minutes",
    icon: AlertTriangle,
    payload: { event_type: "sla_breach", duration_seconds: 180 },
  },
  {
    id: "agent_dropout",
    label: "Agent Dropout",
    description: "Take 3 agents offline for 2 minutes",
    icon: UserMinus,
    payload: { event_type: "agent_dropout", duration_seconds: 120, agent_count: 3 },
  },
  {
    id: "high_abandon",
    label: "High Abandon Rate",
    description: "Force 45% abandon rate for 2 minutes",
    icon: PhoneOff,
    payload: { event_type: "high_abandon", duration_seconds: 120 },
  },
  {
    id: "low_csat",
    label: "Low CSAT Event",
    description: "Skew customer satisfaction scores low for 3 minutes",
    icon: ThumbsDown,
    payload: { event_type: "low_csat", duration_seconds: 180 },
  },
];

function extractApiErrorMessage(error: unknown): string {
  if (error instanceof AxiosError) {
    const data = error.response?.data as
      | { detail?: string | Array<{ msg?: string; loc?: (string | number)[] }>; message?: string }
      | undefined;
    if (typeof data?.detail === "string") return data.detail;
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      const first = data.detail[0];
      if (typeof first?.msg === "string") {
        const field = first.loc?.filter((part) => typeof part === "string").pop();
        return field ? `${field}: ${first.msg}` : first.msg;
      }
    }
    if (typeof data?.message === "string") return data.message;
    return error.message;
  }
  return error instanceof Error ? error.message : "Request failed";
}

function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return [h, m, s].map((v) => String(v).padStart(2, "0")).join(":");
}

function buildStartPayload(
  speedMultiplier: number,
  useRealisticAbandon: boolean,
  abandonPercent: number,
  useRealisticAht: boolean,
  ahtSeconds: number,
  activeAgents: number,
  outboundPercent: number,
  maxAgents: number
) {
  const cappedAgents = Math.min(Math.max(1, activeAgents), maxAgents);
  return {
    speed_multiplier: speedMultiplier,
    abandon_rate_override: useRealisticAbandon ? null : abandonPercent / 100,
    aht_override_seconds: useRealisticAht ? null : ahtSeconds,
    active_agents_override: cappedAgents,
    inject_sla_breach: false,
    inject_spike: false,
    inject_agent_dropout: 0,
    outbound_rate: outboundPercent / 100,
  };
}

export default function SimulationAdminPage() {
  if (!isSimulationEnabled()) {
    return (
      <EmptyState
        title="Simulation unavailable"
        description="The simulation engine is disabled in this environment."
      />
    );
  }

  return <SimulationAdminContent />;
}

function SimulationAdminContent() {
  const qc = useQueryClient();

  const [speedMultiplier, setSpeedMultiplier] = useState(1.0);
  const [useRealisticAbandon, setUseRealisticAbandon] = useState(true);
  const [abandonPercent, setAbandonPercent] = useState(12);
  const [useRealisticAht, setUseRealisticAht] = useState(true);
  const [ahtSeconds, setAhtSeconds] = useState(300);
  const [activeAgents, setActiveAgents] = useState(50);
  const [outboundPercent, setOutboundPercent] = useState(15);

  const [starting, setStarting] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [pausing, setPausing] = useState(false);
  const [resuming, setResuming] = useState(false);
  const [injectingEvent, setInjectingEvent] = useState<string | null>(null);
  const [eventCountdowns, setEventCountdowns] = useState<Record<string, number>>({});

  const { data: status, isLoading } = useQuery({
    queryKey: ["simulation-status"],
    queryFn: async () => {
      const { data } = await apiClient.get<SimulationStatus>("/simulation/status");
      return data;
    },
    refetchInterval: 3000,
  });

  const running = status?.running ?? false;
  const paused = status?.paused ?? false;
  const config = status?.config;
  const maxAgents = Math.max(1, status?.total_agents ?? 50);

  useEffect(() => {
    if (status?.total_agents) {
      setActiveAgents((prev) => Math.min(prev, status.total_agents!));
    }
  }, [status?.total_agents]);

  useEffect(() => {
    if (running && status?.config?.active_agents_override != null) {
      setActiveAgents(status.config.active_agents_override);
    }
  }, [running, status?.config?.active_agents_override]);

  const timeRunningSeconds = useMemo(() => {
    if (!status?.started_at) return 0;
    const started = new Date(status.started_at).getTime();
    return Math.max(0, Math.floor((Date.now() - started) / 1000));
  }, [status?.started_at, status?.interactions_generated]);

  useEffect(() => {
    const timers = Object.entries(eventCountdowns).filter(([, v]) => v > 0);
    if (timers.length === 0) return;

    const interval = setInterval(() => {
      setEventCountdowns((prev) => {
        const next: Record<string, number> = {};
        let changed = false;
        for (const [key, value] of Object.entries(prev)) {
          const updated = value > 0 ? value - 1 : 0;
          if (updated > 0) next[key] = updated;
          if (updated !== value) changed = true;
        }
        return changed ? next : prev;
      });
    }, 1000);

    return () => clearInterval(interval);
  }, [eventCountdowns]);

  const handleStart = useCallback(async () => {
    setStarting(true);
    try {
      const payload = buildStartPayload(
        speedMultiplier,
        useRealisticAbandon,
        abandonPercent,
        useRealisticAht,
        ahtSeconds,
        activeAgents,
        outboundPercent,
        maxAgents
      );
      await apiClient.post("/simulation/start", payload);
      toast.success("Simulation started");
      await qc.invalidateQueries({ queryKey: ["simulation-status"] });
    } catch (error) {
      toast.error(extractApiErrorMessage(error));
    } finally {
      setStarting(false);
    }
  }, [
    speedMultiplier,
    useRealisticAbandon,
    abandonPercent,
    useRealisticAht,
    ahtSeconds,
    activeAgents,
    outboundPercent,
    maxAgents,
    qc,
  ]);

  const handleRestart = useCallback(async () => {
    setRestarting(true);
    try {
      const payload = buildStartPayload(
        speedMultiplier,
        useRealisticAbandon,
        abandonPercent,
        useRealisticAht,
        ahtSeconds,
        activeAgents,
        outboundPercent,
        maxAgents
      );
      const { data } = await apiClient.post<{ deleted_interactions?: number }>(
        "/simulation/restart",
        payload
      );
      const cleared = data.deleted_interactions ?? 0;
      toast.success(
        cleared > 0
          ? `Simulation restarted — Live Operations reset (${cleared} calls cleared)`
          : "Simulation restarted — Live Operations reset"
      );
      setEventCountdowns({});
      await qc.invalidateQueries({ queryKey: ["simulation-status"] });
    } catch (error) {
      toast.error(extractApiErrorMessage(error));
    } finally {
      setRestarting(false);
    }
  }, [
    speedMultiplier,
    useRealisticAbandon,
    abandonPercent,
    useRealisticAht,
    ahtSeconds,
    activeAgents,
    outboundPercent,
    maxAgents,
    qc,
  ]);

  const handleStop = useCallback(async () => {
    setStopping(true);
    try {
      await apiClient.post("/simulation/stop");
      toast.success("Simulation stopped");
      setEventCountdowns({});
      await qc.invalidateQueries({ queryKey: ["simulation-status"] });
    } catch (error) {
      toast.error(extractApiErrorMessage(error));
    } finally {
      setStopping(false);
    }
  }, [qc]);

  const handlePause = useCallback(async () => {
    setPausing(true);
    try {
      await apiClient.post("/simulation/pause");
      toast.success("Simulation paused");
      await qc.invalidateQueries({ queryKey: ["simulation-status"] });
    } catch (error) {
      toast.error(extractApiErrorMessage(error));
    } finally {
      setPausing(false);
    }
  }, [qc]);

  const handleResume = useCallback(async () => {
    setResuming(true);
    try {
      await apiClient.post("/simulation/resume");
      toast.success("Simulation resumed");
      await qc.invalidateQueries({ queryKey: ["simulation-status"] });
    } catch (error) {
      toast.error(extractApiErrorMessage(error));
    } finally {
      setResuming(false);
    }
  }, [qc]);

  const handleInjectEvent = useCallback(
    async (button: EventButton) => {
      setInjectingEvent(button.id);
      try {
        await apiClient.post("/simulation/event", button.payload);
        toast.success(`${button.label} injected for ${button.payload.duration_seconds}s`);
        setEventCountdowns((prev) => ({
          ...prev,
          [button.id]: button.payload.duration_seconds,
        }));
      } catch (error) {
        toast.error(extractApiErrorMessage(error));
      } finally {
        setInjectingEvent(null);
      }
    },
    []
  );

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div>
          <Skeleton className="h-8 w-64" />
          <Skeleton className="mt-2 h-4 w-96" />
        </div>
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-64 w-full" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900 dark:text-slate-100">Simulation Engine</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Generate live data to test dashboards and AI insights
        </p>
      </div>

      {/* Section 1: Status bar */}
      <Card className="shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-4">
            <span
              className={
                running
                  ? paused
                    ? "rounded-full bg-warn/20 px-3 py-1 text-sm font-medium text-warn"
                    : "rounded-full bg-good/20 px-3 py-1 text-sm font-medium text-good"
                  : "rounded-full bg-slate-200 px-3 py-1 text-sm font-medium text-slate-600 dark:bg-slate-700 dark:text-slate-300"
              }
            >
              {running ? (paused ? "Paused" : "Running") : "Stopped"}
            </span>
            {running && (
              <>
                <span className="text-sm text-slate-600 dark:text-slate-400">
                  Interactions: <strong>{status?.interactions_generated ?? 0}</strong>
                </span>
                <span className="text-sm text-slate-600 dark:text-slate-400">
                  Time running: <strong>{formatDuration(timeRunningSeconds)}</strong>
                </span>
              </>
            )}
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => void handleStart()}
              disabled={running || starting}
              className="inline-flex items-center gap-2 rounded-md bg-good px-4 py-2 text-sm font-medium text-white hover:bg-good/90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {starting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              Start
            </button>
            <button
              type="button"
              onClick={() => void handleRestart()}
              disabled={restarting || starting}
              className="inline-flex items-center gap-2 rounded-md bg-amber-600 px-4 py-2 text-sm font-medium text-white hover:bg-amber-600/90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {restarting ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />}
              Restart
            </button>
            <button
              type="button"
              onClick={() => void handlePause()}
              disabled={!running || paused || pausing}
              className="inline-flex items-center gap-2 rounded-md bg-slate-600 px-4 py-2 text-sm font-medium text-white hover:bg-slate-600/90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {pausing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Pause className="h-4 w-4" />}
              Pause
            </button>
            <button
              type="button"
              onClick={() => void handleResume()}
              disabled={!running || !paused || resuming}
              className="inline-flex items-center gap-2 rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600/90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {resuming ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
              Resume
            </button>
            <button
              type="button"
              onClick={() => void handleStop()}
              disabled={!running || stopping}
              className="inline-flex items-center gap-2 rounded-md bg-critical px-4 py-2 text-sm font-medium text-white hover:bg-critical/90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {stopping ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              Stop
            </button>
          </div>
        </div>
      </Card>

      {/* Section 2: Configuration */}
      <Card className="shadow-sm">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">Configuration</h2>
        <p className="mt-1 text-xs text-slate-500">
          Changes take effect on next Start or Restart. Restart clears today&apos;s live data and begins from zero.
        </p>

        <div className="mt-4 space-y-6">
          <div>
            <label className="text-sm font-medium text-slate-700 dark:text-slate-300">
              Speed Multiplier: {speedMultiplier.toFixed(2)}x
            </label>
            <input
              type="range"
              min={0.25}
              max={5}
              step={0.25}
              value={speedMultiplier}
              onChange={(e) => setSpeedMultiplier(parseFloat(e.target.value))}
              className="mt-2 w-full"
            />
            <p className="mt-1 text-xs text-slate-500">1 interaction every ~8-15s at 1x</p>
          </div>

          <div>
            <label className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={useRealisticAbandon}
                onChange={(e) => setUseRealisticAbandon(e.target.checked)}
              />
              Use realistic random rate
            </label>
            {!useRealisticAbandon && (
              <div className="mt-2">
                <label className="text-xs text-slate-500">Abandon rate (%)</label>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={abandonPercent}
                  onChange={(e) => setAbandonPercent(Number(e.target.value))}
                  className="mt-1 w-32 rounded border px-2 py-1 text-sm dark:bg-slate-800"
                />
              </div>
            )}
          </div>

          <div>
            <label className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={useRealisticAht}
                onChange={(e) => setUseRealisticAht(e.target.checked)}
              />
              Use realistic random AHT
            </label>
            {!useRealisticAht && (
              <div className="mt-2">
                <label className="text-xs text-slate-500">AHT (seconds)</label>
                <input
                  type="number"
                  min={30}
                  max={3600}
                  value={ahtSeconds}
                  onChange={(e) => setAhtSeconds(Number(e.target.value))}
                  className="mt-1 w-32 rounded border px-2 py-1 text-sm dark:bg-slate-800"
                />
              </div>
            )}
          </div>

          <div>
            <label className="text-sm font-medium text-slate-700 dark:text-slate-300">
              Active Agents: {activeAgents}
            </label>
            <input
              type="range"
              min={1}
              max={maxAgents}
              step={1}
              value={Math.min(activeAgents, maxAgents)}
              onChange={(e) => setActiveAgents(Number(e.target.value))}
              className="mt-2 w-full"
            />
            <div className="mt-2 flex items-center gap-2">
              <input
                type="number"
                min={1}
                max={maxAgents}
                value={Math.min(activeAgents, maxAgents)}
                onChange={(e) => {
                  const next = Number(e.target.value);
                  if (!Number.isNaN(next)) {
                    setActiveAgents(Math.min(Math.max(1, next), maxAgents));
                  }
                }}
                className="w-20 rounded border px-2 py-1 text-sm dark:bg-slate-800"
              />
              <span className="text-xs text-slate-500">
                of {maxAgents} agents available in this tenant
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Controls how many agents are simulated as available on Live Operations
            </p>
          </div>

          <div>
            <label className="text-sm font-medium text-slate-700 dark:text-slate-300">
              Outbound Rate: {outboundPercent}%
            </label>
            <input
              type="range"
              min={0}
              max={50}
              step={5}
              value={outboundPercent}
              onChange={(e) => setOutboundPercent(Number(e.target.value))}
              className="mt-2 w-full"
            />
            <p className="mt-1 text-xs text-slate-500">
              Percentage of interactions that are outbound campaign calls
            </p>
          </div>
        </div>
      </Card>

      {/* Section 3: Business event injection */}
      <Card className="shadow-sm">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">Inject Business Event</h2>
        {!running && (
          <p className="mt-2 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-900/30 dark:text-amber-200">
            Start the simulation before injecting events.
          </p>
        )}
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {EVENT_BUTTONS.map((button) => {
            const Icon = button.icon;
            const countdown = eventCountdowns[button.id];
            const busy = injectingEvent === button.id;
            return (
              <button
                key={button.id}
                type="button"
                onClick={() => void handleInjectEvent(button)}
                disabled={!running || busy}
                className="relative flex flex-col items-start rounded-lg border p-4 text-left hover:border-brand-500 hover:bg-brand-50/50 disabled:cursor-not-allowed disabled:opacity-50 dark:hover:bg-brand-900/20"
              >
                <div className="flex w-full items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {busy ? (
                      <Loader2 className="h-5 w-5 animate-spin text-brand-600" />
                    ) : (
                      <Icon className="h-5 w-5 text-brand-600" />
                    )}
                    <span className="font-medium text-slate-900 dark:text-slate-100">{button.label}</span>
                  </div>
                  {countdown ? (
                    <span className="rounded-full bg-brand-100 px-2 py-0.5 text-xs font-medium text-brand-700 dark:bg-brand-900/40 dark:text-brand-300">
                      {countdown}s
                    </span>
                  ) : null}
                </div>
                <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">{button.description}</p>
              </button>
            );
          })}
        </div>
      </Card>

      {/* Section 4: Live stats */}
      <Card className="shadow-sm">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">Live Generation Stats</h2>
        {!running ? (
          <div className="mt-4">
            <EmptyState
              title="Simulation is not running"
              description="Start the simulation to see live stats"
            />
          </div>
        ) : (
          <>
            <div className="mt-4 grid gap-4 sm:grid-cols-3">
              <div className="rounded-md border p-3">
                <p className="text-xs uppercase text-slate-500">Interactions Generated</p>
                <p className="mt-1 text-2xl font-semibold">{status?.interactions_generated ?? 0}</p>
              </div>
              <div className="rounded-md border p-3">
                <p className="text-xs uppercase text-slate-500">Time Running</p>
                <p className="mt-1 text-2xl font-semibold">{formatDuration(timeRunningSeconds)}</p>
              </div>
              <div className="rounded-md border p-3">
                <p className="text-xs uppercase text-slate-500">Current Speed</p>
                <p className="mt-1 text-2xl font-semibold">
                  {(config?.speed_multiplier ?? speedMultiplier).toFixed(2)}x
                </p>
              </div>
            </div>
            <div className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
              <p>
                <span className="text-slate-500">Abandon Rate:</span>{" "}
                {config?.abandon_rate_override != null
                  ? `${Math.round(config.abandon_rate_override * 100)}%`
                  : "Realistic random"}
              </p>
              <p>
                <span className="text-slate-500">AHT:</span>{" "}
                {config?.aht_override_seconds != null
                  ? `${config.aht_override_seconds}s`
                  : "Realistic random"}
              </p>
              <p>
                <span className="text-slate-500">Active Agents:</span>{" "}
                {config?.active_agents_override ?? activeAgents}
              </p>
              <p>
                <span className="text-slate-500">Outbound Rate:</span>{" "}
                {Math.round((config?.outbound_rate ?? outboundPercent / 100) * 100)}%
              </p>
            </div>
          </>
        )}
      </Card>
    </div>
  );
}
