"use client";

import { useRef } from "react";
import { Download } from "lucide-react";
import { LineChart } from "@/components/charts/LineChart";
import { BarChart } from "@/components/charts/BarChart";
import { DonutChart } from "@/components/charts/DonutChart";
import { Skeleton } from "@/components/ui/Skeleton";
import { downloadChartAsPng } from "@/lib/exportChart";
import type { ChartConfig } from "@/types/reports";

type Props = {
  chartConfig: ChartConfig | null;
  loading: boolean;
  reportName?: string;
};

export function ReportChartCard({ chartConfig, loading, reportName = "report" }: Props) {
  const chartRef = useRef<HTMLDivElement>(null);

  if (loading) {
    return (
      <div className="mb-4 rounded-lg border border-gray-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-900">
        <Skeleton className="h-5 w-48" />
        <Skeleton className="mt-2 h-4 w-64" />
        <Skeleton className="mt-4 h-[280px] w-full" />
      </div>
    );
  }

  if (!chartConfig || chartConfig.chart_type === "none") {
    return null;
  }

  const dateStamp = new Date().toISOString().slice(0, 10);
  const safeName = reportName.replace(/[^\w\-]+/g, "_");

  const onDownload = () => {
    if (!chartRef.current) return;
    void downloadChartAsPng(chartRef.current, `${safeName}_chart_${dateStamp}.png`);
  };

  return (
    <div className="mb-4 rounded-lg border border-gray-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-900">
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-slate-900 dark:text-white">{chartConfig.title}</h3>
          <p className="text-xs text-slate-500 dark:text-slate-400">{chartConfig.subtitle}</p>
        </div>
        <button
          type="button"
          onClick={onDownload}
          className="flex items-center gap-1 rounded border px-2 py-1 text-xs hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-800"
          aria-label="Download chart as PNG"
        >
          <Download className="h-3.5 w-3.5" /> Download Chart
        </button>
      </div>
      <div ref={chartRef}>
        {chartConfig.chart_type === "line" && (
          <LineChart
            title=""
            data={chartConfig.data.map((d) => ({
              timestamp: String(d.timestamp ?? ""),
              value: Number(d.value),
              series: d.series,
            }))}
            height={280}
            showLegend={chartConfig.series_count > 1}
            hideHeader
          />
        )}
        {chartConfig.chart_type === "bar" && (
          <BarChart
            title=""
            data={chartConfig.data.map((d) => ({
              label: String(d.label ?? ""),
              value: Number(d.value),
              series: d.series,
            }))}
            height={280}
            horizontal={chartConfig.data.length > 8}
            hideHeader
          />
        )}
        {chartConfig.chart_type === "donut" && (
          <DonutChart
            title=""
            data={chartConfig.data.map((d, i) => ({
              label: String(d.label ?? ""),
              value: Number(d.value),
              color: d.color ?? ["#1A3A6B", "#2563eb", "#3b82f6", "#60a5fa", "#93c5fd", "#cbd5e1"][i % 6],
            }))}
            height={240}
            hideHeader
            showPercentLabels
          />
        )}
      </div>
    </div>
  );
}
