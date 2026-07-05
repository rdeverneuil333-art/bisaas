"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bell, Moon, Sun, ChevronDown } from "lucide-react";
import { DateRangePicker } from "./DateRangePicker";
import { useUiStore, type GlobalFilters } from "@/stores/uiStore";
import { useMetricsQueryInvalidation } from "@/hooks/useMetrics";
import { apiClient } from "@/services/apiClient";
import { cn } from "@/lib/utils";

const CHANNELS = ["voice", "chat", "email", "sms"];

type FilterKey = "connectorIds" | "queueIds" | "agentIds" | "channels";

const FILTER_LABELS: Record<FilterKey, string> = {
  connectorIds: "Connector",
  queueIds: "Queue",
  agentIds: "Agent",
  channels: "Channel",
};

export function TopBar() {
  const pageTitle = useUiStore((s) => s.pageTitle);
  const darkMode = useUiStore((s) => s.darkMode);
  const toggleDarkMode = useUiStore((s) => s.toggleDarkMode);
  const filters = useUiStore((s) => s.selectedFilters);
  const setFilters = useUiStore((s) => s.setFilters);
  const [openFilter, setOpenFilter] = useState<FilterKey | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  useMetricsQueryInvalidation();

  const { data: connectorOptions = [] } = useQuery({
    queryKey: ["filter-connectors"],
    queryFn: async () => {
      const { data } = await apiClient.get("/connectors");
      return (data.items ?? []) as { connector_id: string; display_name?: string; platform: string }[];
    },
  });

  const { data: agentOptions = [] } = useQuery({
    queryKey: ["filter-agents"],
    queryFn: async () => {
      const { data } = await apiClient.get("/agents");
      return (data.items ?? []) as { agent_id: string; name?: string }[];
    },
  });

  const { data: queueOptions = [] } = useQuery({
    queryKey: ["filter-queues"],
    queryFn: async () => {
      const { data } = await apiClient.get("/queues");
      return (data.items ?? []) as { queue_id: string; name?: string }[];
    },
  });

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) {
        setOpenFilter(null);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const toggleValue = (key: FilterKey, value: string) => {
    const current = filters[key];
    const next = current.includes(value) ? current.filter((v) => v !== value) : [...current, value];
    setFilters({ [key]: next } as Partial<GlobalFilters>);
  };

  const optionsFor = (key: FilterKey): { id: string; label: string }[] => {
    if (key === "connectorIds") {
      return connectorOptions.map((c) => ({
        id: c.connector_id,
        label: c.display_name || c.platform,
      }));
    }
    if (key === "agentIds") {
      return agentOptions.map((a) => ({
        id: a.agent_id,
        label: a.name || a.agent_id,
      }));
    }
    if (key === "queueIds") {
      return queueOptions.map((q) => ({
        id: q.queue_id,
        label: q.name || q.queue_id,
      }));
    }
    return CHANNELS.map((ch) => ({ id: ch, label: ch }));
  };

  return (
    <header className="sticky top-0 z-10 border-b bg-white/95 backdrop-blur dark:bg-slate-900/95">
      <div className="flex flex-col gap-3 px-4 py-3 lg:flex-row lg:items-center lg:justify-between">
        <h1 className="text-xl font-semibold text-slate-900 dark:text-white">{pageTitle}</h1>
        <div className="flex flex-wrap items-center gap-2">
          <DateRangePicker />
          <div className="relative flex flex-wrap gap-1" ref={panelRef} aria-label="Global filters">
            {(Object.keys(FILTER_LABELS) as FilterKey[]).map((key) => {
              const count = filters[key].length;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setOpenFilter(openFilter === key ? null : key)}
                  className={cn(
                    "flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs capitalize focus-visible:ring-2 focus-visible:ring-brand-500",
                    count > 0
                      ? "border-brand-600 bg-brand-50 text-brand-700 dark:bg-brand-900/30"
                      : "text-slate-600 dark:border-slate-600"
                  )}
                  aria-expanded={openFilter === key}
                  aria-label={`Filter by ${FILTER_LABELS[key]}`}
                >
                  {FILTER_LABELS[key]}
                  {count > 0 && <span>({count})</span>}
                  <ChevronDown className="h-3 w-3" />
                </button>
              );
            })}
            {openFilter && (
              <div className="absolute left-0 top-full z-20 mt-1 max-h-48 w-56 overflow-y-auto rounded-lg border bg-white p-2 shadow-lg dark:bg-slate-900">
                {optionsFor(openFilter).length === 0 ? (
                  <p className="px-2 py-1 text-xs text-slate-500">No options available</p>
                ) : (
                  optionsFor(openFilter).map((opt) => (
                    <label
                      key={opt.id}
                      className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-sm hover:bg-slate-50 dark:hover:bg-slate-800"
                    >
                      <input
                        type="checkbox"
                        checked={filters[openFilter].includes(opt.id)}
                        onChange={() => toggleValue(openFilter, opt.id)}
                        aria-label={`Filter ${FILTER_LABELS[openFilter]}: ${opt.label}`}
                      />
                      {opt.label}
                    </label>
                  ))
                )}
                {filters[openFilter].length > 0 && (
                  <button
                    type="button"
                    className="mt-1 w-full rounded px-2 py-1 text-xs text-brand-600 hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-brand-500"
                    onClick={() => setFilters({ [openFilter]: [] } as Partial<GlobalFilters>)}
                    aria-label={`Clear ${FILTER_LABELS[openFilter]} filter`}
                  >
                    Clear {FILTER_LABELS[openFilter]}
                  </button>
                )}
              </div>
            )}
          </div>
          <button
            type="button"
            className="rounded-full p-2 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-800"
            aria-label="Notifications"
          >
            <Bell className="h-5 w-5" />
          </button>
          <button
            type="button"
            onClick={toggleDarkMode}
            className="rounded-full p-2 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-800"
            aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
          >
            {darkMode ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
          </button>
        </div>
      </div>
    </header>
  );
}
