"use client";

import { useEffect, useMemo, useState } from "react";
import { Download, Search } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { HelpSubnav } from "@/components/help/HelpSubnav";
import { HelpGuideSectionView } from "@/components/help/HelpGuideSectionView";
import { UNIT_LABELS } from "@/lib/metricPresets";
import { useUiStore } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";
import toast from "react-hot-toast";
import { cn } from "@/lib/utils";

export type MetricsDictionaryEntry = {
  id: string;
  label: string;
  category: string;
  unit: string;
  kind: "historical" | "realtime";
  surfaces: string;
  formula: string;
  scope: string;
  notes?: string;
};

export type MetricsDictionaryPayload = {
  meta: {
    title: string;
    subtitle: string;
    version: string;
    updated: string;
  };
  predicates: Record<string, string>;
  intro_sections: Array<{ id: string; title: string; paragraphs: string[] }>;
  historical_metrics: MetricsDictionaryEntry[];
  realtime_metrics: MetricsDictionaryEntry[];
  live_metric_map: Array<{ historical: string; live: string; notes: string }>;
  tenant_settings: Array<{ setting: string; affects: string; default: string }>;
  categories: string[];
  counts: { historical: number; realtime: number; total: number };
};

type MetricFilter = "all" | "historical" | "realtime";

function unitLabel(unit: string) {
  return UNIT_LABELS[unit] ?? unit;
}

export function MetricsDictionaryPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const [payload, setPayload] = useState<MetricsDictionaryPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("All");
  const [metricFilter, setMetricFilter] = useState<MetricFilter>("all");
  const [downloading, setDownloading] = useState(false);

  useEffect(() => setPageTitle("Metrics Dictionary"), [setPageTitle]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiClient.get<MetricsDictionaryPayload>("/help/metrics-dictionary");
        if (!cancelled) setPayload(res.data);
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "Could not load metrics dictionary");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const allMetrics = useMemo(() => {
    if (!payload) return [];
    return [...payload.historical_metrics, ...payload.realtime_metrics];
  }, [payload]);

  const categoryOptions = useMemo(() => {
    if (!payload) return ["All"];
    const cats = new Set(allMetrics.map((m) => m.category));
    return ["All", ...Array.from(cats).sort()];
  }, [allMetrics, payload]);

  const filteredMetrics = useMemo(() => {
    const q = query.trim().toLowerCase();
    return allMetrics.filter((metric) => {
      if (metricFilter === "historical" && metric.kind !== "historical") return false;
      if (metricFilter === "realtime" && metric.kind !== "realtime") return false;
      if (category !== "All" && metric.category !== category) return false;
      if (!q) return true;
      const haystack = [metric.id, metric.label, metric.category, metric.formula, metric.scope, metric.notes ?? "", metric.surfaces]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [allMetrics, category, metricFilter, query]);

  const metricsByCategory = useMemo(() => {
    const grouped = new Map<string, MetricsDictionaryEntry[]>();
    for (const metric of filteredMetrics) {
      const list = grouped.get(metric.category) ?? [];
      list.push(metric);
      grouped.set(metric.category, list);
    }
    const order = payload?.categories ?? [];
    const sortedKeys = [
      ...order.filter((c) => grouped.has(c)),
      ...Array.from(grouped.keys()).filter((c) => !order.includes(c)).sort(),
    ];
    return sortedKeys.map((key) => ({ category: key, metrics: grouped.get(key) ?? [] }));
  }, [filteredMetrics, payload?.categories]);

  const downloadPdf = async () => {
    setDownloading(true);
    try {
      const res = await apiClient.get("/help/metrics-dictionary.pdf", { responseType: "blob" });
      const blob = res.data as Blob;
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "CCPulse_Metrics_Data_Dictionary.pdf";
      anchor.click();
      URL.revokeObjectURL(url);
      toast.success("Metrics dictionary PDF downloaded.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not download PDF");
    } finally {
      setDownloading(false);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto w-full max-w-7xl space-y-6">
        <HelpSubnav />
        <Card className="text-sm text-slate-500">Loading metrics dictionary…</Card>
      </div>
    );
  }

  if (error || !payload) {
    return (
      <div className="mx-auto w-full max-w-7xl space-y-6">
        <HelpSubnav />
        <Card className="text-sm text-red-600 dark:text-red-400">{error ?? "Dictionary unavailable"}</Card>
      </div>
    );
  }

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 lg:flex-row">
      <aside className="lg:w-72 lg:shrink-0">
        <Card className="lg:sticky lg:top-24">
          <p className="text-sm font-semibold text-brand-700 dark:text-accent">Browse metrics</p>
          <div className="relative mt-3">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search metrics…"
              className="input-field pl-9 text-sm"
              aria-label="Search metrics dictionary"
            />
          </div>
          <div className="mt-4 space-y-3">
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-500">Type</label>
            <select
              value={metricFilter}
              onChange={(e) => setMetricFilter(e.target.value as MetricFilter)}
              className="input-field w-full text-sm"
              aria-label="Filter by metric type"
            >
              <option value="all">All metrics ({payload.counts.total})</option>
              <option value="historical">Historical ({payload.counts.historical})</option>
              <option value="realtime">Live Operations ({payload.counts.realtime})</option>
            </select>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-500">Category</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="input-field w-full text-sm"
              aria-label="Filter by category"
            >
              {categoryOptions.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </div>
          <nav className="mt-4 max-h-[20rem] space-y-1 overflow-y-auto text-sm" aria-label="Metric categories">
            {metricsByCategory.map(({ category: cat }) => (
              <a
                key={cat}
                href={`#category-${cat.replace(/[^a-zA-Z0-9]+/g, "-").toLowerCase()}`}
                className="block rounded-lg px-2 py-1.5 text-slate-600 transition hover:bg-brand-50 hover:text-brand-800 dark:text-slate-300 dark:hover:bg-brand-900/40 dark:hover:text-white"
              >
                {cat}
              </a>
            ))}
          </nav>
        </Card>
      </aside>

      <div className="min-w-0 flex-1 space-y-8">
        <HelpSubnav />

        <Card>
          <SectionHeader
            title={payload.meta.title}
            description={`${payload.meta.subtitle} · Version ${payload.meta.version} · Updated ${payload.meta.updated}`}
            action={
              <Button onClick={() => void downloadPdf()} disabled={downloading} className="gap-2">
                <Download className="h-4 w-4" aria-hidden />
                {downloading ? "Preparing PDF…" : "Download PDF"}
              </Button>
            }
          />
          <div className="mt-4 flex flex-wrap gap-2 text-xs">
            <span className="rounded-full bg-brand-100 px-3 py-1 font-medium text-brand-800 dark:bg-brand-900/50 dark:text-brand-100">
              {payload.counts.total} total metrics
            </span>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-slate-700 dark:bg-brand-900/30 dark:text-slate-200">
              {payload.counts.historical} historical
            </span>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-slate-700 dark:bg-brand-900/30 dark:text-slate-200">
              {payload.counts.realtime} live
            </span>
          </div>
        </Card>

        {payload.intro_sections.map((section) => (
          <Card key={section.id} id={section.id} className="scroll-mt-28">
            <HelpGuideSectionView
              section={{
                id: section.id,
                title: section.title,
                paragraphs: section.paragraphs,
              }}
            />
          </Card>
        ))}

        {metricsByCategory.map(({ category: cat, metrics }) => (
          <Card
            key={cat}
            id={`category-${cat.replace(/[^a-zA-Z0-9]+/g, "-").toLowerCase()}`}
            className="scroll-mt-28 space-y-4"
          >
            <h2 className="font-display text-2xl font-semibold text-slate-900 dark:text-white">{cat}</h2>
            <div className="overflow-x-auto rounded-xl border border-slate-200/80 dark:border-slate-700">
              <table className="min-w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500 dark:bg-brand-900/50 dark:text-slate-400">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Metric ID</th>
                    <th className="px-4 py-3 font-semibold">Display name</th>
                    <th className="px-4 py-3 font-semibold">Unit</th>
                    <th className="px-4 py-3 font-semibold">Type</th>
                    <th className="px-4 py-3 font-semibold">Where used</th>
                    <th className="px-4 py-3 font-semibold">Definition / formula</th>
                    <th className="px-4 py-3 font-semibold">Scope & filters</th>
                  </tr>
                </thead>
                <tbody>
                  {metrics.map((metric) => (
                    <tr key={`${metric.kind}-${metric.id}`} className="border-t border-slate-100 dark:border-slate-800">
                      <td className="px-4 py-3 font-mono text-xs text-slate-600 dark:text-slate-300">{metric.id}</td>
                      <td className="px-4 py-3 font-medium text-slate-800 dark:text-slate-100">{metric.label}</td>
                      <td className="px-4 py-3 text-slate-600 dark:text-slate-300">{unitLabel(metric.unit)}</td>
                      <td className="px-4 py-3">
                        <span
                          className={cn(
                            "rounded-full px-2 py-0.5 text-xs font-medium",
                            metric.kind === "realtime"
                              ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200"
                              : "bg-slate-100 text-slate-700 dark:bg-brand-900/40 dark:text-slate-200"
                          )}
                        >
                          {metric.kind === "realtime" ? "Live" : "Historical"}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-slate-600 dark:text-slate-300">{metric.surfaces}</td>
                      <td className="max-w-md px-4 py-3 text-slate-700 dark:text-slate-200">
                        {metric.formula}
                        {metric.notes ? (
                          <span className="mt-1 block text-xs text-slate-500 dark:text-slate-400">{metric.notes}</span>
                        ) : null}
                      </td>
                      <td className="px-4 py-3 text-slate-600 dark:text-slate-300">{metric.scope}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        ))}

        {filteredMetrics.length === 0 && (
          <Card className="text-sm text-slate-500">No metrics match your search or filters.</Card>
        )}

        <Card id="live-mapping" className="scroll-mt-28 space-y-4">
          <h2 className="font-display text-2xl font-semibold text-slate-900 dark:text-white">
            Historical → Live KPI mapping
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            Dashboard Builder uses these mappings when overlaying live values on historical metric tiles.
          </p>
          <HelpGuideSectionView
            section={{
              id: "live-mapping-table",
              title: "Dashboard Builder mappings",
              table: {
                headers: ["Historical metric ID", "Live KPI key", "Notes"],
                rows: payload.live_metric_map.map((row) => [row.historical, row.live, row.notes]),
              },
            }}
          />
        </Card>

        <Card id="tenant-settings" className="scroll-mt-28 space-y-4">
          <h2 className="font-display text-2xl font-semibold text-slate-900 dark:text-white">
            Tenant settings affecting metrics
          </h2>
          <HelpGuideSectionView
            section={{
              id: "tenant-settings-table",
              title: "Configuration reference",
              table: {
                headers: ["Setting", "Affects", "Typical default"],
                rows: payload.tenant_settings.map((row) => [row.setting, row.affects, row.default]),
              },
            }}
          />
        </Card>
      </div>
    </div>
  );
}
