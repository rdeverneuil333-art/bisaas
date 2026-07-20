"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { ExternalLink, Trash2 } from "lucide-react";
import { useUiStore } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";
import { Button } from "@/components/ui/Button";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { MetricPickerPanel } from "@/components/metrics/MetricPickerPanel";
import { DashboardWidgetCard } from "@/components/dashboards/DashboardWidget";
import type { MetricCatalogResponse, ReportFilters } from "@/types/reports";
import type { DashboardRefreshResponse, SavedDashboard } from "@/types/dashboards";

const CHANNELS = ["voice", "chat", "email", "sms"];

export default function DashboardBuilderPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const globalFilters = useUiStore((s) => s.selectedFilters);
  const qc = useQueryClient();

  const [metrics, setMetrics] = useState<string[]>([]);
  const [dashboardName, setDashboardName] = useState("");
  const [selectedDashboardId, setSelectedDashboardId] = useState<string | null>(null);
  const [dashboardFilters, setDashboardFilters] = useState<ReportFilters>({});
  const [preview, setPreview] = useState<DashboardRefreshResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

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

  useEffect(() => {
    setDashboardFilters({
      agent_ids: globalFilters.agentIds,
      queue_ids: globalFilters.queueIds,
      channels: globalFilters.channels,
      connector_ids: globalFilters.connectorIds,
    });
  }, [globalFilters]);

  const buildPayload = () => ({
    name: dashboardName || "Untitled Dashboard",
    config: {
      metrics,
      filters: dashboardFilters,
      refresh_interval_seconds: 30,
    },
  });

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

  const loadDashboard = async (dashboard: SavedDashboard) => {
    try {
      const { data } = await apiClient.get<SavedDashboard>(`/dashboards/${dashboard.dashboard_id}`);
      setSelectedDashboardId(data.dashboard_id);
      setDashboardName(data.name);
      setMetrics(data.config?.metrics ?? []);
      setDashboardFilters(data.config?.filters ?? {});
      setPreview(null);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not load dashboard");
    }
  };

  const deleteDashboard = async (dashboard: SavedDashboard) => {
    if (!confirm(`Delete ${dashboard.name}? This cannot be undone.`)) return;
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
      <aside className="w-full shrink-0 space-y-4 lg:w-64">
        <div className="card card-padding">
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
                  onClick={() => void deleteDashboard(dashboard)}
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
        </div>
      </aside>

      <div className="min-w-0 flex-1 space-y-6">
        <section className="card card-padding">
          <MetricPickerPanel
            catalog={catalog}
            selected={metrics}
            onChange={setMetrics}
            description={`${catalog?.total_count ?? 0} contact-centre metrics · ${metrics.length} selected for this dashboard`}
          />
        </section>

        <section className="card card-padding">
          <SectionHeader
            title="Filters"
            description="Optional filters applied when the dashboard refreshes (today's data, auto-refresh every 30s on launch)."
          />
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            {(["agent_ids", "queue_ids", "channels", "connector_ids"] as const).map((key) => {
              const labels: Record<string, string> = {
                agent_ids: "Agent IDs",
                queue_ids: "Queue IDs",
                channels: "Channels",
                connector_ids: "Connector IDs",
              };
              const options =
                key === "channels"
                  ? CHANNELS.map((c) => ({ id: c, label: c }))
                  : (dashboardFilters[key] ?? []).map((id) => ({ id, label: id }));
              return (
                <div key={key}>
                  <p className="text-xs font-semibold uppercase text-slate-500">{labels[key]}</p>
                  <p className="mt-1 text-xs text-slate-400">
                    Inherited from top-bar filters. Adjust on the dashboard using global filters.
                  </p>
                  <div className="mt-1 flex flex-wrap gap-2 text-sm">
                    {options.length === 0 && <span className="text-slate-400">None</span>}
                    {options.map((option) => (
                      <span key={option.id} className="rounded-full bg-slate-100 px-2 py-0.5 dark:bg-slate-800">
                        {option.label}
                      </span>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {preview && (
          <section className="card card-padding">
            <SectionHeader title="Preview" description="How widgets will appear on the live dashboard" />
            <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {preview.widgets.map((widget) => (
                <DashboardWidgetCard key={widget.metric_id} widget={widget} />
              ))}
            </div>
          </section>
        )}

        <div className="card card-padding flex flex-wrap items-center gap-3">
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
        </div>
      </div>
    </div>
  );
}
