"use client";

import { useMemo, useState } from "react";
import { DataTable } from "@/components/tables/DataTable";
import { ReportChartCard } from "@/components/reports/ReportChartCard";
import { ReportDrillDownModal } from "@/components/reports/ReportDrillDownModal";
import {
  buildReportTableColumns,
  formatReportDisplayValue,
  formatReportRows,
  type MetricCatalogMaps,
} from "@/lib/reportUtils";
import { isMetricColumnDrillable } from "@/lib/reportDrilldown";
import type { ChartConfig, ReportConfig, ReportDisplayMode } from "@/types/reports";

type Props = {
  rows: Record<string, unknown>[];
  chartConfig: ChartConfig | null;
  displayMode: ReportDisplayMode;
  metricMaps: MetricCatalogMaps;
  reportMetricIds?: string[];
  loading?: boolean;
  reportName?: string;
  preview?: boolean;
  reportId?: string;
  reportConfig?: ReportConfig;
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
  reportId,
  reportConfig,
}: Props) {
  const showChartOutput = displayMode === "chart" || displayMode === "both";
  const showTableOutput = displayMode === "table" || displayMode === "both";
  const chartAvailable = Boolean(chartConfig && chartConfig.chart_type !== "none");
  const drillDownEnabled = Boolean(reportId && reportConfig && !preview);

  const [drillDownTarget, setDrillDownTarget] = useState<{
    row: Record<string, unknown>;
    columnKey: string;
  } | null>(null);

  const formattedRows = useMemo(() => formatReportRows(rows), [rows]);

  const columns = useMemo(() => {
    const base = buildReportTableColumns(formattedRows, metricMaps, reportMetricIds);
    if (!drillDownEnabled || !reportConfig) {
      return base;
    }
    return base.map((column) => ({
      ...column,
      render: (row: Record<string, unknown>) => {
        const value = formatReportDisplayValue(row[column.key]);
        if (
          isMetricColumnDrillable(String(column.key), row, reportConfig, metricMaps)
        ) {
          return (
            <button
              type="button"
              className="cursor-pointer text-brand-700 underline-offset-2 hover:underline dark:text-accent"
              title="View underlying interactions"
              onClick={() => setDrillDownTarget({ row, columnKey: String(column.key) })}
            >
              {value}
            </button>
          );
        }
        return value;
      },
    }));
  }, [formattedRows, metricMaps, reportMetricIds, drillDownEnabled, reportConfig]);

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
      {drillDownEnabled && showTableOutput && !loading && formattedRows.length > 0 && (
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Click a metric value to view the underlying interactions for that cell.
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
      {drillDownEnabled && reportId && reportConfig && drillDownTarget && (
        <ReportDrillDownModal
          open
          onClose={() => setDrillDownTarget(null)}
          reportId={reportId}
          reportConfig={reportConfig}
          metricMaps={metricMaps}
          columnKey={drillDownTarget.columnKey}
          row={drillDownTarget.row}
        />
      )}
    </div>
  );
}
