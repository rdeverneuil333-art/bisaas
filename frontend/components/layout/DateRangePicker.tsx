"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useUiStore } from "@/stores/uiStore";
import { DateRangeSelector } from "@/components/layout/DateRangeSelector";

export function DateRangePicker() {
  const dateRange = useUiStore((s) => s.dateRange);
  const setDateRange = useUiStore((s) => s.setDateRange);
  const qc = useQueryClient();

  return (
    <DateRangeSelector
      value={dateRange}
      onChange={(range) => {
        setDateRange(range);
        void qc.invalidateQueries();
      }}
    />
  );
}
