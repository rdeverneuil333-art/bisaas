"use client";

import { useMemo } from "react";
import { DataTable } from "@/components/tables/DataTable";
import { ReportChartCard } from "@/components/reports/ReportChartCard";
import {
  buildReportTableColumns,
  formatReportRows,
  type MetricCatalogMaps,
} from "@/lib/reportUtils";
import type { ChartConfig, ReportDisplayMode } from "@/types/reports";

type Props = {
  rows: Record<string, unknown>[];
  chartConfig: ChartConfig | null;
  displayMode: ReportDisplayMode;
  metricMaps: MetricCatalogMaps;
  reportMetricIds?: string[];
  loading?: boolean;
  reportName?: string;
  preview?: boolean;
};

export function ReportResultsPanel({
  rows,
  chartConfig,
  displayMode,
  metricMaps,
  reportMetricIds = [],
  loading = false,
  reportName = "report",
  preview = false,
}: Props) {
  const showChartOutput = displayMode === "chart" || displayMode === "both";
  const showTableOutput = displayMode === "table" || displayMode === "both";
  const chartAvailable = Boolean(chartConfig && chartConfig.chart_type !== "none");

  const formattedRows = useMemo(() => formatReportRows(rows), [rows]);

  const columns = useMemo(
    () => buildReportTableColumns(formattedRows, metricMaps, reportMetricIds),
    [formattedRows, metricMaps, reportMetricIds]
  );

  return (
    <div className="space-y-4">
      {showChartOutput && (loading || rows.length > 0 || chartConfig) && (
        <ReportChartCard chartConfig={chartConfig} loading={loading} reportName={reportName} />
      )}
      {showChartOutput && !loading && !chartAvailable && rows.length > 0 && (
        <p className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-800/50 dark:text-slate-300">
          No chart is available for this report configuration. Switch to Table or Both to view the data,
          or adjust metrics and grouping to enable a chart.
        </p>
      )}
      {showTableOutput && (
        <DataTable
          columns={columns}
          data={formattedRows}
          pagination={!preview}
          searchable={!preview}
          exportable={!preview}
          loading={loading}
        />
      )}
    </div>
  );
}
