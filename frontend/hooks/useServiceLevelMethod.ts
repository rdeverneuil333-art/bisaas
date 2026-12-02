"use client";

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/services/apiClient";
import {
  DEFAULT_SERVICE_LEVEL_METHOD,
  isServiceLevelMethod,
  serviceLevelOption,
  type ServiceLevelMethod,
} from "@/lib/serviceLevel";
import { useServiceLevelStore } from "@/stores/serviceLevelStore";

/** The Service Level calculation this viewer sees: their own choice, else the tenant default. */
export function useServiceLevelMethod() {
  const override = useServiceLevelStore((s) => s.override);
  const setOverride = useServiceLevelStore((s) => s.setOverride);
  const { data } = useQuery({
    queryKey: ["service-level-methods"],
    queryFn: async () => {
      const { data } = await apiClient.get<{ default: string }>("/metrics/service-level-methods");
      return data;
    },
    staleTime: 60_000,
  });
  const tenantDefault: ServiceLevelMethod = isServiceLevelMethod(data?.default)
    ? data.default
    : DEFAULT_SERVICE_LEVEL_METHOD;
  const method: ServiceLevelMethod = override ?? tenantDefault;
  return { method, tenantDefault, override, setOverride, option: serviceLevelOption(method) };
}
