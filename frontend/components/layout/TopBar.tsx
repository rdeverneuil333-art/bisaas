"use client";

import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Moon, Sun, ChevronDown, X, Menu } from "lucide-react";
import { DateRangePicker } from "./DateRangePicker";
import { CheckboxListActions } from "@/components/ui/CheckboxListActions";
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
  const pathname = usePathname();
  const pageTitle = useUiStore((s) => s.pageTitle);
  const darkMode = useUiStore((s) => s.darkMode);
  const toggleDarkMode = useUiStore((s) => s.toggleDarkMode);
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  const filters = useUiStore((s) => s.selectedFilters);
  const setFilters = useUiStore((s) => s.setFilters);
  const [openFilter, setOpenFilter] = useState<FilterKey | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  const hideGlobalFilters = pathname.startsWith("/dashboard/realtime");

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

  const activeFilterCount = Object.values(filters).reduce((sum, arr) => sum + arr.length, 0);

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

  const selectAllFilter = (key: FilterKey) => {
    const allIds = optionsFor(key).map((opt) => opt.id);
    setFilters({ [key]: allIds } as Partial<GlobalFilters>);
  };

  const unselectAllFilter = (key: FilterKey) => {
    setFilters({ [key]: [] } as Partial<GlobalFilters>);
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

  const clearAllFilters = () => {
    setFilters({ connectorIds: [], queueIds: [], agentIds: [], channels: [] });
  };

  return (
    <header className="sticky top-0 z-20 shrink-0 border-b border-slate-200/80 bg-white/80 backdrop-blur-xl dark:border-slate-700/60 dark:bg-brand-950/80">
      <div className="flex flex-col gap-4 px-4 py-4 sm:px-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <button
            type="button"
            onClick={toggleSidebar}
            className="btn-ghost -ml-1 rounded-full p-2.5 lg:hidden"
            aria-label="Open navigation menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div>
            <h1 className="font-display text-xl font-semibold tracking-tight text-slate-900 dark:text-white">
              {pageTitle}
            </h1>
            {!hideGlobalFilters && activeFilterCount > 0 && (
              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                {activeFilterCount} filter{activeFilterCount !== 1 ? "s" : ""} applied
              </p>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!hideGlobalFilters && (
            <>
              <DateRangePicker />

              <div className="relative flex flex-wrap items-center gap-1.5" ref={panelRef} aria-label="Global filters">
            {(Object.keys(FILTER_LABELS) as FilterKey[]).map((key) => {
              const count = filters[key].length;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setOpenFilter(openFilter === key ? null : key)}
                  className={count > 0 ? "filter-pill-active" : "filter-pill-inactive"}
                  aria-expanded={openFilter === key}
                  aria-label={`Filter by ${FILTER_LABELS[key]}`}
                >
                  {FILTER_LABELS[key]}
                  {count > 0 && (
                    <span className="flex h-4 min-w-[1rem] items-center justify-center rounded-full bg-brand-600 px-1 text-[10px] font-semibold text-white dark:bg-accent">
                      {count}
                    </span>
                  )}
                  <ChevronDown className={cn("h-3 w-3 transition", openFilter === key && "rotate-180")} />
                </button>
              );
            })}

            {activeFilterCount > 0 && (
              <button
                type="button"
                onClick={clearAllFilters}
                className="filter-pill-inactive text-critical hover:border-critical/30 hover:bg-critical-light/50"
                aria-label="Clear all filters"
              >
                <X className="h-3 w-3" />
                Clear
              </button>
            )}

            {openFilter && (
              <div className="absolute left-0 top-full z-30 mt-2 w-64 overflow-hidden rounded-2xl border border-slate-200/80 bg-white/80 shadow-float backdrop-blur-xl dark:border-slate-600 dark:bg-brand-900/80">
                <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-3 py-2 dark:border-slate-700">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    {FILTER_LABELS[openFilter]}
                  </p>
                  <CheckboxListActions
                    totalCount={optionsFor(openFilter).length}
                    selectedCount={filters[openFilter].length}
                    onSelectAll={() => selectAllFilter(openFilter)}
                    onUnselectAll={() => unselectAllFilter(openFilter)}
                  />
                </div>
                <div className="scrollbar-thin max-h-52 overflow-y-auto p-2">
                  {optionsFor(openFilter).length === 0 ? (
                    <p className="px-2 py-3 text-sm text-slate-500">No options available</p>
                  ) : (
                    optionsFor(openFilter).map((opt) => (
                      <label
                        key={opt.id}
                        className="flex cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition hover:bg-slate-50 dark:hover:bg-brand-800/50"
                      >
                        <input
                          type="checkbox"
                          checked={filters[openFilter].includes(opt.id)}
                          onChange={() => toggleValue(openFilter, opt.id)}
                          className="rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                          aria-label={`Filter ${FILTER_LABELS[openFilter]}: ${opt.label}`}
                        />
                        <span className="truncate">{opt.label}</span>
                      </label>
                    ))
                  )}
                </div>
                {filters[openFilter].length > 0 && (
                  <div className="border-t border-slate-100 p-2 dark:border-slate-700">
                    <button
                      type="button"
                      className="w-full rounded-lg px-2 py-1.5 text-xs font-medium text-brand-600 transition hover:bg-brand-50 dark:text-accent dark:hover:bg-brand-800/50"
                      onClick={() => setFilters({ [openFilter]: [] } as Partial<GlobalFilters>)}
                    >
                      Clear {FILTER_LABELS[openFilter]}
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
            </>
          )}

          <div className={cn("ml-1 flex items-center gap-1", !hideGlobalFilters && "border-l border-slate-200 pl-2 dark:border-slate-700")}>
            <button
              type="button"
              onClick={toggleDarkMode}
              className="btn-ghost rounded-full p-2.5"
              aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
            >
              {darkMode ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}
