"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

export type DateRangePreset =
  | "today"
  | "yesterday"
  | "last7"
  | "last30"
  | "thisMonth"
  | "custom";

export type DateRange = {
  preset: DateRangePreset;
  from: string;
  to: string;
};

export type GlobalFilters = {
  connectorIds: string[];
  queueIds: string[];
  agentIds: string[];
  channels: string[];
};

type UiState = {
  dateRange: DateRange;
  selectedFilters: GlobalFilters;
  sidebarOpen: boolean;
  darkMode: boolean;
  pageTitle: string;
  setDateRange: (range: DateRange) => void;
  setFilters: (filters: Partial<GlobalFilters>) => void;
  toggleSidebar: () => void;
  setSidebarOpen: (open: boolean) => void;
  toggleDarkMode: () => void;
  setPageTitle: (title: string) => void;
};

const today = new Date();
const start = new Date(today);
start.setHours(0, 0, 0, 0);

export const useUiStore = create<UiState>()(
  persist(
    (set, get) => ({
      dateRange: {
        preset: "last7",
        from: new Date(start.getTime() - 6 * 86400000).toISOString(),
        to: today.toISOString(),
      },
      selectedFilters: { connectorIds: [], queueIds: [], agentIds: [], channels: [] },
      sidebarOpen: true,
      darkMode: false,
      pageTitle: "Overview",
      setDateRange: (range) => set({ dateRange: range }),
      setFilters: (filters) =>
        set({ selectedFilters: { ...get().selectedFilters, ...filters } }),
      toggleSidebar: () => set({ sidebarOpen: !get().sidebarOpen }),
      setSidebarOpen: (open) => set({ sidebarOpen: open }),
      toggleDarkMode: () => {
        const next = !get().darkMode;
        if (typeof document !== "undefined") {
          document.documentElement.classList.toggle("dark", next);
        }
        set({ darkMode: next });
      },
      setPageTitle: (title) => set({ pageTitle: title }),
    }),
    { name: "ccaas-ui", partialize: (s) => ({ darkMode: s.darkMode, sidebarOpen: s.sidebarOpen, dateRange: s.dateRange }) }
  )
);
