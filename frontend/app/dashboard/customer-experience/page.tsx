"use client";

import { useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { GaugeChart } from "@/components/charts/GaugeChart";
import { BarChart } from "@/components/charts/BarChart";
import { DonutChart } from "@/components/charts/DonutChart";
import { LineChart } from "@/components/charts/LineChart";
import { KPICard } from "@/components/widgets/KPICard";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { useUiStore } from "@/stores/uiStore";
import { useCxMetrics, useFcrTrend, buildFilterParams } from "@/hooks/useMetrics";
import { apiClient } from "@/services/apiClient";

export default function CustomerExperiencePage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const filters = useUiStore((s) => s.selectedFilters);
  const subtitle = `${new Date(dateRange.from).toLocaleDateString()} – ${new Date(dateRange.to).toLocaleDateString()}`;

  const { data: cx, isLoading, isError, refetch } = useCxMetrics();
  const {
    data: trend,
    isError: trendError,
    refetch: refetchTrend,
  } = useFcrTrend();

  const { data: surveys = [], isError: surveysError, refetch: refetchSurveys } = useQuery({
    queryKey: ["cx-surveys", dateRange, filters],
    queryFn: async () => {
      const { data } = await apiClient.get("/interactions", {
        params: { ...buildFilterParams(dateRange, filters), limit: 100 },
      });
      const items = (data.items ?? []) as {
        interaction_id: string;
        agent_name?: string;
        csat_score?: number | null;
        started_at?: string;
      }[];
      return items
        .filter((i) => i.csat_score != null)
        .slice(0, 20)
        .map((i) => ({
          interaction_id: i.interaction_id,
          agent: i.agent_name ?? "—",
          score: i.csat_score,
          timestamp: i.started_at ? new Date(i.started_at).toLocaleString() : "—",
        }));
    },
  });

  useEffect(() => setPageTitle("Customer Experience"), [setPageTitle]);

  const npsDonutData = useMemo(() => {
    const nps = cx?.nps_breakdown;
    if (!nps) return [];
    const promoterCount = nps.promoter_count ?? nps.promoter_pct ?? 0;
    const passiveCount = nps.passive_count ?? nps.neutral_pct ?? 0;
    const detractorCount = nps.detractor_count ?? nps.detractor_pct ?? 0;
    return [
      { label: "Promoters", value: promoterCount, color: "#16a34a" },
      { label: "Passives", value: passiveCount, color: "#d97706" },
      { label: "Detractors", value: detractorCount, color: "#dc2626" },
    ];
  }, [cx?.nps_breakdown]);

  if (isError) {
    return <ErrorCard message="Could not load customer experience metrics." onRetry={() => void refetch()} />;
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-6 md:grid-cols-3">
        <div className="rounded-lg border bg-white p-6 dark:bg-slate-900">
          {isLoading ? (
            <p className="text-sm text-slate-500">Loading CSAT…</p>
          ) : (
            <GaugeChart
              value={cx?.csat_avg ?? 0}
              min={0}
              max={5}
              thresholds={[
                { value: 3, color: "#dc2626" },
                { value: 4, color: "#d97706" },
                { value: 4.5, color: "#16a34a" },
              ]}
              label="CSAT Score"
            />
          )}
        </div>
        <div className="rounded-lg border bg-white p-6 dark:bg-slate-900">
          {isLoading ? (
            <p className="text-sm text-slate-500">Loading NPS…</p>
          ) : (
            <DonutChart
              title="Net Promoter Score"
              data={npsDonutData}
              centerValue={String(Math.round(cx?.nps_score ?? 0))}
              centerLabel="NPS"
              showPercentLabels
            />
          )}
        </div>
        <KPICard
          title="Survey Response Rate"
          value={cx?.survey_response_rate ?? 0}
          unit="percent"
          loading={isLoading}
        />
      </div>
      {trendError ? (
        <ErrorCard message="Could not load FCR rate trend." onRetry={() => void refetchTrend()} />
      ) : (
        <LineChart
          title="FCR Rate Trend"
          subtitle={subtitle}
          data={(trend ?? []).map((p) => ({
            timestamp: p.timestamp,
            value: p.value,
          }))}
          loading={isLoading}
        />
      )}
      <BarChart
        title="CSAT Distribution"
        subtitle={subtitle}
        data={cx?.csat_distribution ?? []}
        showPercentLabels
        loading={isLoading}
      />
      <section aria-label="Recent survey responses">
        <h2 className="mb-2 font-semibold">Recent Survey Responses</h2>
        {surveysError ? (
          <ErrorCard message="Could not load survey responses." onRetry={() => void refetchSurveys()} />
        ) : (
          <DataTable
            columns={[
              { key: "interaction_id", label: "Interaction ID", sortable: true },
              { key: "agent", label: "Agent", sortable: true },
              { key: "score", label: "Score", sortable: true },
              { key: "timestamp", label: "Timestamp", sortable: true },
            ]}
            data={surveys}
            pagination={false}
            loading={isLoading}
          />
        )}
      </section>
    </div>
  );
}
