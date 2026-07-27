"use client";

import { useCallback, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AxiosError } from "axios";
import { ChevronRight, Loader2 } from "lucide-react";
import { apiClient } from "@/services/apiClient";
import {
  extractDrillDownRowContext,
  type DrillDownResponse,
} from "@/lib/reportDrilldown";
import { resolveMetricId, type MetricCatalogMaps } from "@/lib/reportUtils";
import type { ReportConfig } from "@/types/reports";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";

type Props = {
  open: boolean;
  onClose: () => void;
  reportId: string;
  reportConfig: ReportConfig;
  metricMaps: MetricCatalogMaps;
  columnKey: string;
  row: Record<string, unknown>;
};

const INTERACTION_COLUMNS: { key: keyof DrillDownResponse["items"][number]; label: string }[] = [
  { key: "started_at", label: "Started" },
  { key: "agent_name", label: "Agent" },
  { key: "queue_name", label: "Queue" },
  { key: "direction", label: "Direction" },
  { key: "channel", label: "Channel" },
  { key: "duration_seconds", label: "Duration (s)" },
  { key: "queue_time_seconds", label: "Queue (s)" },
  { key: "abandoned", label: "Abandoned" },
  { key: "disposition_name", label: "Disposition" },
  { key: "csat_score", label: "CSAT" },
  { key: "fcr", label: "FCR" },
];

function formatCellValue(value: unknown): string {
  if (value == null || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "string" && value.includes("T")) {
    const date = new Date(value);
    if (!Number.isNaN(date.getTime())) {
      return date.toLocaleString();
    }
  }
  return String(value);
}

function formatDrillDownError(error: unknown): string {
  if (error instanceof AxiosError) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object" && "message" in detail) {
      return String((detail as { message?: string }).message);
    }
  }
  if (error instanceof Error) return error.message;
  return "Could not load drill-down data.";
}

export function ReportDrillDownModal({
  open,
  onClose,
  reportId,
  reportConfig,
  metricMaps,
  columnKey,
  row,
}: Props) {
  const metricId = resolveMetricId(columnKey, metricMaps);
  const rowContext = extractDrillDownRowContext(row, reportConfig.group_by);
  const [cursor, setCursor] = useState<string | null>(null);
  const [accumulated, setAccumulated] = useState<DrillDownResponse["items"]>([]);

  useEffect(() => {
    if (open) {
      setCursor(null);
      setAccumulated([]);
    }
  }, [open, columnKey, row, reportId]);

  const { data, isLoading, isFetching, isError, error, refetch } = useQuery({
    queryKey: ["report-drilldown", reportId, metricId, rowContext, cursor],
    enabled: open && Boolean(metricId),
    queryFn: async () => {
      const { data: response } = await apiClient.get<DrillDownResponse>(
        `/reports/${reportId}/drill-down`,
        {
          params: {
            metric: metricId,
            row: JSON.stringify(rowContext),
            limit: 50,
            ...(cursor ? { cursor } : {}),
          },
        }
      );
      return response;
    },
  });

  useEffect(() => {
    if (!data) return;
    setAccumulated((prev) => {
      if (!cursor) {
        return data.items;
      }
      const ids = new Set(prev.map((item) => item.interaction_id));
      const next = data.items.filter((item) => !ids.has(item.interaction_id));
      return next.length ? [...prev, ...next] : prev;
    });
  }, [data, cursor]);

  const loadMore = useCallback(() => {
    if (data?.next_cursor) {
      setCursor(data.next_cursor);
    }
  }, [data?.next_cursor]);

  const metricLabel = data?.metric_label ?? metricMaps.labelById.get(metricId ?? "") ?? "Interactions";

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="Report drill-down"
      title={metricLabel}
      description={data?.context_label ?? (open ? "Loading context…" : undefined)}
      placement="drawer"
      size="xl"
      footer={
        data?.has_more ? (
          <div className="flex w-full items-center justify-between gap-3">
            <p className="text-sm text-slate-500">
              Showing {accumulated.length} interaction{accumulated.length === 1 ? "" : "s"}
            </p>
            <Button variant="secondary" onClick={loadMore} disabled={isFetching} className="gap-1.5">
              {isFetching ? <Loader2 className="h-4 w-4 animate-spin" /> : <ChevronRight className="h-4 w-4" />}
              Load more
            </Button>
          </div>
        ) : undefined
      }
    >
      {(isLoading || (isFetching && accumulated.length === 0)) && (
        <div className="flex items-center justify-center gap-2 py-16 text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin" />
          Loading interactions…
        </div>
      )}
      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300">
          {formatDrillDownError(error)}
          <Button variant="secondary" size="sm" className="ml-3" onClick={() => void refetch()}>
            Retry
          </Button>
        </div>
      )}
      {!isLoading && !isError && accumulated.length === 0 && (
        <p className="py-16 text-center text-sm text-slate-500">
          No interactions match this metric and row context.
        </p>
      )}
      {accumulated.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-700">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500 dark:bg-slate-800/60">
              <tr>
                {INTERACTION_COLUMNS.map((column) => (
                  <th key={column.key} className="px-3 py-2 font-medium">
                    {column.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {accumulated.map((item) => (
                <tr key={item.interaction_id} className="border-t border-slate-100 dark:border-slate-800">
                  {INTERACTION_COLUMNS.map((column) => (
                    <td key={column.key} className="whitespace-nowrap px-3 py-2">
                      {formatCellValue(item[column.key])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Modal>
  );
}
