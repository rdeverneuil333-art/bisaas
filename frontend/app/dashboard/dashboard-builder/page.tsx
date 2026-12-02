"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ServiceLevelMethodSelect } from "@/components/metrics/ServiceLevelMethodSelect";
import { isServiceLevelMethod, type ServiceLevelMethod } from "@/lib/serviceLevel";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { ExternalLink, PhoneIncoming, Radio, Trash2, User } from "lucide-react";
import { useUiStore } from "@/stores/uiStore";
import { useTenantStore } from "@/stores/tenantStore";
import { apiClient } from "@/services/apiClient";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { Card } from "@/components/ui/Card";
import { MetricPickerPanel } from "@/components/metrics/MetricPickerPanel";
import { DashboardWidgetCard } from "@/components/dashboards/DashboardWidget";
import { ConfigVersionHistory } from "@/components/config/ConfigVersionHistory";
import { SlicerBar } from "@/components/slicers/SlicerBar";
import { usePageSlicers } from "@/hooks/usePageSlicers";
import { CHANNEL_OPTIONS } from "@/lib/slicerFilters";
import type { MetricCatalogResponse, ReportFilters } from "@/types/reports";
import type { DashboardRefreshResponse, SavedDashboard } from "@/types/dashboards";

const SLICER_KEYS = ["queue_ids", "agent_ids", "channels", "connector_ids"] as const;

export default function DashboardBuilderPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const queues = useTenantStore((s) => s.queues);
  const agents = useTenantStore((s) => s.agents);
  const connectors = useTenantStore((s) => s.connectors);
  const qc = useQueryClient();

  const [metrics, setMetrics] = useState<string[]>([]);
  const [slMethod, setSlMethod] = useState<ServiceLevelMethod | null>(null);
  const [dashboardName, setDashboardName] = useState("");
  const [selectedDashboardId, setSelectedDashboardId] = useState<string | null>(null);
  const [preview, setPreview] = useState<DashboardRefreshResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [dashboardToDelete, setDashboardToDelete] = useState<SavedDashboard | null>(null);
  const skipRefreshRef = useRef(false);

  const { values, setSlicerValue, clearAll } = usePageSlicers([...SLICER_KEYS]);

  const { data: catalog } = useQuery({
    queryKey: ["metrics-catalog"],
    queryFn: async () => {
      const { data } = await apiClient.get<MetricCatalogResponse>("/metrics/catalog");
      return data;
    },
  });

  const { data: saved = [], isError, refetch } = useQuery({
    queryKey: ["saved-dashboards"],
    queryFn: async () => {
      const { data } = await apiClient.get("/dashboards");
      return (data.items ?? []) as SavedDashboard[];
    },
  });

  useEffect(() => setPageTitle("Dashboard Builder"), [setPageTitle]);

  const filtersFromValues = useCallback((): ReportFilters => {
    return {
      agent_ids: values.agent_ids?.length ? values.agent_ids : undefined,
      queue_ids: values.queue_ids?.length ? values.queue_ids : undefined,
      channels: values.channels?.length ? values.channels : undefined,
      connector_ids: values.connector_ids?.length ? values.connector_ids : undefined,
    };
  }, [values]);

  const buildPayload = () => ({
    name: dashboardName || "Untitled Dashboard",
    config: {
      metrics,
      filters: filtersFromValues(),
      refresh_interval_seconds: 30,
      ...(slMethod ? { service_level_method: slMethod } : {}),
    },
  });

  const slicerConfigs = useMemo(
    () => [
      {
        key: "queue_ids",
        label: "Queue",
        type: "multi-select" as const,
        icon: <PhoneIncoming className="h-3.5 w-3.5" />,
        options: queues.map((q) => ({ value: q.queue_id, label: q.name ?? q.queue_id })),
      },
      {
        key: "agent_ids",
        label: "Agent",
        type: "multi-select" as const,
        icon: <User className="h-3.5 w-3.5" />,
        options: agents.map((a) => ({ value: a.agent_id, label: a.name ?? a.agent_id })),
      },
      {
        key: "channels",
        label: "Channel",
        type: "multi-select" as const,
        icon: <Radio className="h-3.5 w-3.5" />,
        options: [...CHANNEL_OPTIONS],
      },
      {
        key: "connector_ids",
        label: "Connector",
        type: "multi-select" as const,
        options: connectors.map((c) => ({
          value: c.connector_id,
          label: c.display_name ?? c.platform,
        })),
      },
    ],
    [queues, agents, connectors]
  );

  const ensureDashboardId = async (): Promise<string> => {
    const payload = buildPayload();
    if (selectedDashboardId) {
      await apiClient.put(`/dashboards/${selectedDashboardId}`, payload);
      return selectedDashboardId;
    }
    if (!dashboardName.trim()) {
      throw new Error("Enter a dashboard name before saving.");
    }
    const { data } = await apiClient.post("/dashboards", payload);
    const id = data.dashboard_id as string;
    setSelectedDashboardId(id);
    void qc.invalidateQueries({ queryKey: ["saved-dashboards"] });
    return id;
  };

  const refreshPreview = useCallback(async (dashboardId: string) => {
    if (metrics.length === 0) return;
    setPreviewLoading(true);
    try {
      const { data } = await apiClient.post<DashboardRefreshResponse>(`/dashboards/${dashboardId}/refresh`);
      setPreview(data);
    } catch {
      setPreview(null);
    } finally {
      setPreviewLoading(false);
    }
  }, [metrics.length]);

  useEffect(() => {
    if (!selectedDashboardId || metrics.length === 0 || skipRefreshRef.current) return;
    void (async () => {
      try {
        await apiClient.put(`/dashboards/${selectedDashboardId}`, buildPayload());
        await refreshPreview(selectedDashboardId);
      } catch {
        /* preview refresh is best-effort on slicer change */
      }
    })();
  }, [values, selectedDashboardId, metrics.length, refreshPreview, slMethod]);

  const loadDashboard = async (dashboard: SavedDashboard) => {
    try {
      const { data } = await apiClient.get<SavedDashboard>(`/dashboards/${dashboard.dashboard_id}`);
      skipRefreshRef.current = true;
      setSelectedDashboardId(data.dashboard_id);
      setDashboardName(data.name);
      setMetrics(data.config?.metrics ?? []);
      setSlMethod(isServiceLevelMethod(data.config?.service_level_method) ? data.config.service_level_method : null);
      const filters = data.config?.filters ?? {};
      setSlicerValue("queue_ids", filters.queue_ids ?? []);
      setSlicerValue("agent_ids", filters.agent_ids ?? []);
      setSlicerValue("channels", filters.channels ?? []);
      setSlicerValue("connector_ids", filters.connector_ids ?? []);
      setPreview(null);
      skipRefreshRef.current = false;
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not load dashboard");
    }
  };

  const deleteDashboard = async (dashboard: SavedDashboard) => {
    setDeletingId(dashboard.dashboard_id);
    try {
      await apiClient.delete(`/dashboards/${dashboard.dashboard_id}`);
      if (selectedDashboardId === dashboard.dashboard_id) {
        setSelectedDashboardId(null);
        setDashboardName("");
        setMetrics([]);
        setPreview(null);
      }
      void qc.invalidateQueries({ queryKey: ["saved-dashboards"] });
      toast.success("Dashboard deleted.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not delete dashboard");
    } finally {
      setDeletingId(null);
      setDashboardToDelete(null);
    }
  };

  const saveDashboard = async () => {
    try {
      await ensureDashboardId();
      toast.success("Dashboard saved.");
      void qc.invalidateQueries({ queryKey: ["saved-dashboards"] });
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save dashboard");
    }
  };

  const previewDashboard = async () => {
    if (metrics.length === 0) {
      toast.error("Select at least one metric.");
      return;
    }
    setPreviewLoading(true);
    try {
      const id = await ensureDashboardId();
      const { data } = await apiClient.post<DashboardRefreshResponse>(`/dashboards/${id}/refresh`);
      setPreview(data);
      toast.success("Preview refreshed.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not refresh preview");
      setPreview(null);
    } finally {
      setPreviewLoading(false);
    }
  };

  const launchDashboard = async () => {
    try {
      const id = await ensureDashboardId();
      window.open(`/display/${id}`, "_blank", "noopener,noreferrer");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not launch dashboard");
    }
  };

  if (isError) {
    return (
      <div className="p-6">
        <ErrorCard message="Could not load saved dashboards." onRetry={() => void refetch()} />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6 lg:flex-row">
      <ConfirmDialog
        open={dashboardToDelete !== null}
        title="Delete dashboard"
        description={
          dashboardToDelete
            ? `Delete "${dashboardToDelete.name}"? This cannot be undone.`
            : "This cannot be undone."
        }
        confirmLabel="Delete"
        loading={deletingId !== null}
        onConfirm={() => dashboardToDelete && void deleteDashboard(dashboardToDelete)}
        onCancel={() => setDashboardToDelete(null)}
      />
      <aside className="w-full shrink-0 space-y-4 lg:w-64">
        <Card>
          <h3 className="section-title text-base">Saved Dashboards</h3>
          <ul className="space-y-1 text-sm">
            {saved.map((dashboard) => (
              <li key={dashboard.dashboard_id} className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => void loadDashboard(dashboard)}
                  className={`min-w-0 flex-1 rounded px-2 py-1 text-left hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-800 ${
                    selectedDashboardId === dashboard.dashboard_id ? "bg-brand-50 dark:bg-brand-900/30" : ""
                  }`}
                >
                  <span className="block truncate">{dashboard.name}</span>
                </button>
                <button
                  type="button"
                  onClick={() => window.open(`/display/${dashboard.dashboard_id}`, "_blank", "noopener,noreferrer")}
                  className="rounded p-1 text-slate-400 hover:bg-brand-50 hover:text-brand-600"
                  aria-label={`Launch ${dashboard.name} in new tab`}
                >
                  <ExternalLink className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setDashboardToDelete(dashboard)}
                  disabled={deletingId === dashboard.dashboard_id}
                  className="rounded p-1 text-slate-400 hover:bg-critical/10 hover:text-critical disabled:opacity-50"
                  aria-label={`Delete dashboard ${dashboard.name}`}
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            ))}
            {saved.length === 0 && <li className="text-slate-500">No saved dashboards yet</li>}
          </ul>
        </Card>
        {selectedDashboardId && (
          <ConfigVersionHistory
            resourceType="dashboards"
            resourceId={selectedDashboardId}
            onRestored={() => {
              const current = saved.find((d) => d.dashboard_id === selectedDashboardId);
              if (current) void loadDashboard(current);
            }}
          />
        )}
      </aside>

      <div className="min-w-0 flex-1 space-y-6">
        <Card>
          <MetricPickerPanel
            catalog={catalog}
            selected={metrics}
            onChange={setMetrics}
            description={`${catalog?.total_count ?? 0} contact-centre metrics · ${metrics.length} selected for this dashboard`}
          />
        </Card>

        <Card>
          <SectionHeader
            title="Filters"
            description="Page-local slicers applied when the dashboard refreshes (today's data, auto-refresh every 30s on launch)."
          />
          <SlicerBar
            slicers={slicerConfigs}
            values={values}
            onChange={setSlicerValue}
            onClear={clearAll}
            className="-mx-2 mt-3 rounded-lg border"
          />
          {metrics.some((m) => m === "service_level" || m === "sla_compliance" || m === "sla_trend") ? (
            <ServiceLevelMethodSelect
              id="dashboard-sl-method"
              className="mt-3 max-w-sm"
              value={slMethod}
              onChange={setSlMethod}
            />
          ) : null}
        </Card>

        {preview && (
          <Card>
            <SectionHeader title="Preview" description="How widgets will appear on the live dashboard" />
            <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {preview.widgets.map((widget) => (
                <DashboardWidgetCard key={widget.metric_id} widget={widget} />
              ))}
            </div>
          </Card>
        )}

        <Card className="flex flex-wrap items-center gap-3">
          <input
            type="text"
            placeholder="Dashboard name"
            value={dashboardName}
            onChange={(e) => setDashboardName(e.target.value)}
            className="input-field max-w-xs"
          />
          <Button onClick={() => void previewDashboard()} disabled={previewLoading}>
            {previewLoading ? "Refreshing…" : "Preview"}
          </Button>
          <Button variant="secondary" onClick={() => void saveDashboard()}>
            Save
          </Button>
          <Button variant="secondary" onClick={() => void launchDashboard()} className="gap-1.5">
            <ExternalLink className="h-4 w-4" />
            Launch in New Tab
          </Button>
        </Card>
      </div>
    </div>
  );
}
