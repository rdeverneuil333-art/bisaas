"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { ServiceLevelMethod } from "@/lib/serviceLevel";

type ServiceLevelState = {
  /** This viewer's choice; null follows the tenant default. Kept in this browser only. */
  override: ServiceLevelMethod | null;
  setOverride: (m: ServiceLevelMethod | null) => void;
};

export const useServiceLevelStore = create<ServiceLevelState>()(
  persist(
    (set) => ({
      override: null,
      setOverride: (override) => set({ override }),
    }),
    { name: "ccpulse-service-level-method" }
  )
);
