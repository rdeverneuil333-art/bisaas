"use client";

import { useMemo, useRef } from "react";
import { Download } from "lucide-react";
import { LineChart } from "@/components/charts/LineChart";
import { BarChart } from "@/components/charts/BarChart";
import { DonutChart } from "@/components/charts/DonutChart";
import {
  computeReportBarLayout,
  computeReportLineLayout,
  type BarPoint,
  type LinePoint,
} from "@/components/charts/chart-data-utils";
import { Skeleton } from "@/components/ui/Skeleton";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { downloadChartAsPng } from "@/lib/exportChart";
import type { ChartConfig } from "@/types/reports";

type Props = {
  chartConfig: ChartConfig | null;
  loading: boolean;
  reportName?: string;
};

export function ReportChartCard({ chartConfig, loading, reportName = "report" }: Props) {
  const chartRef = useRef<HTMLDivElement>(null);

  const barPoints = useMemo<BarPoint[]>(() => {
    if (!chartConfig || chartConfig.chart_type !== "bar") return [];
    return chartConfig.data.map((d) => ({
      label: String(d.label ?? ""),
      value: Number(d.value),
      series: d.series,
    }));
  }, [chartConfig]);

  const linePoints = useMemo<LinePoint[]>(() => {
    if (!chartConfig || chartConfig.chart_type !== "line") return [];
    return chartConfig.data.map((d) => ({
      timestamp: String(d.timestamp ?? ""),
      value: Number(d.value),
      series: d.series,
    }));
  }, [chartConfig]);

  const barLayout = useMemo(() => {
    const multiSeries = (chartConfig?.series_count ?? 1) > 1;
    return computeReportBarLayout(barPoints, { multiSeries });
  }, [barPoints, chartConfig?.series_count]);

  const lineLayout = useMemo(() => computeReportLineLayout(linePoints), [linePoints]);

  if (loading) {
    return (
      <Card className="mb-4">
        <Skeleton className="h-5 w-48" />
        <Skeleton className="mt-2 h-4 w-64" />
        <Skeleton className="mt-4 h-[300px] w-full" />
      </Card>
    );
  }

  if (!chartConfig || chartConfig.chart_type === "none") {
    return null;
  }

  const dateStamp = new Date().toISOString().slice(0, 10);
  const safeName = reportName.replace(/[^\w\-]+/g, "_");
  const showLegend = chartConfig.series_count > 1;

  const onDownload = () => {
    if (!chartRef.current) return;
    void downloadChartAsPng(chartRef.current, `${safeName}_chart_${dateStamp}.png`);
  };

  return (
    <Card className="mb-4">
      <CardHeader
        title={chartConfig.title}
        subtitle={chartConfig.subtitle}
        action={
          <Button variant="secondary" size="sm" onClick={onDownload} className="gap-1.5">
            <Download className="h-3.5 w-3.5" />
            Download
          </Button>
        }
      />
      <div ref={chartRef}>
        {chartConfig.chart_type === "line" && (
          <LineChart
            title=""
            data={linePoints}
            height={lineLayout.height}
            margin={lineLayout.margin}
            showLegend={showLegend}
            hideHeader
          />
        )}
        {chartConfig.chart_type === "bar" && (
          <BarChart
            title=""
            data={barPoints}
            height={barLayout.height}
            margin={barLayout.margin}
            horizontal={barLayout.horizontal}
            showLegend={showLegend}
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
            height={300}
            hideHeader
            fillContainer
            showPercentLabels
          />
        )}
      </div>
    </Card>
  );
}
