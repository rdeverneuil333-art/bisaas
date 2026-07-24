"use client";

import { useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plug, PhoneIncoming, Radio, Star } from "lucide-react";
import { GaugeChart } from "@/components/charts/GaugeChart";
import { PercentRingChart } from "@/components/charts/PercentRingChart";
import { BarChart } from "@/components/charts/BarChart";
import { DonutChart } from "@/components/charts/DonutChart";
import { LineChart } from "@/components/charts/LineChart";
import { KPICard } from "@/components/widgets/KPICard";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { EmptyState } from "@/components/ui/EmptyState";
import { Card } from "@/components/ui/Card";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { SlicerBar } from "@/components/slicers/SlicerBar";
import { useUiStore } from "@/stores/uiStore";
import { useTenantStore } from "@/stores/tenantStore";
import { buildFilterParams } from "@/hooks/useMetrics";
import { usePageSlicers } from "@/hooks/usePageSlicers";
import { CHANNEL_OPTIONS, CSAT_MIN_OPTIONS, mergeSlicerWithGlobalFilters } from "@/lib/slicerFilters";
import { apiClient } from "@/services/apiClient";
import { percentChange, previousPeriodRange, trendDirection } from "@/lib/periodCompare";

const SLICER_KEYS = ["queue_ids", "channels", "connector_ids", "csat_min"] as const;

export default function CustomerExperiencePage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const dateRange = useUiStore((s) => s.dateRange);
  const globalFilters = useUiStore((s) => s.selectedFilters);
  const queues = useTenantStore((s) => s.queues);
  const connectors = useTenantStore((s) => s.connectors);
  const subtitle = `${new Date(dateRange.from).toLocaleDateString()} – ${new Date(dateRange.to).toLocaleDateString()}`;
  const prevRange = previousPeriodRange(dateRange.from, dateRange.to);

  const { values, setSlicerValue, clearAll, toApiParams, hasActiveSlicers } = usePageSlicers(
    [...SLICER_KEYS],
    { apiKeys: ["queue_ids", "channels", "connector_ids"] }
  );

  const effectiveFilters = useMemo(
    () => mergeSlicerWithGlobalFilters(globalFilters, toApiParams()),
    [globalFilters, values, toApiParams]
  );

  const params = useMemo(() => buildFilterParams(dateRange, effectiveFilters), [dateRange, effectiveFilters]);

  const { data: cx, isLoading, isError, refetch } = useQuery({
    queryKey: ["metrics-cx", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/cx", { params });
      return data as {
        csat_avg: number;
        nps_score: number;
        fcr_rate: number;
        survey_response_rate: number;
        repeat_contact_count: number;
        repeat_contact_rate: number;
        repeat_by_queue: { label: string; count: number; rate: number }[];
        repeat_by_channel: { label: string; count: number; rate: number }[];
        csat_distribution: { label: string; value: number }[];
        nps_breakdown: {
          promoter_pct: number;
          neutral_pct: number;
          detractor_pct: number;
          promoter_count?: number;
          passive_count?: number;
          detractor_count?: number;
        };
      };
    },
    refetchInterval: 30_000,
  });

  const {
    data: trend,
    isError: trendError,
    refetch: refetchTrend,
  } = useQuery({
    queryKey: ["metrics-fcr-trend", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/trend", {
        params: { ...params, metric: "fcr", interval: "day" },
      });
      if (!Array.isArray(data)) throw new Error("Invalid FCR trend response");
      return data as { timestamp: string; value: number }[];
    },
    refetchInterval: 30_000,
  });

  const {
    data: repeatTrend,
    isError: repeatTrendError,
    refetch: refetchRepeatTrend,
  } = useQuery({
    queryKey: ["metrics-repeat-contact-trend", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/trend", {
        params: { ...params, metric: "repeat_contact", interval: "day" },
      });
      if (!Array.isArray(data)) throw new Error("Invalid repeat contact trend response");
      return data as { timestamp: string; value: number }[];
    },
    refetchInterval: 30_000,
  });

  const { data: prevCx } = useQuery({
    queryKey: ["metrics-cx-prev", prevRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/metrics/cx", {
        params: { ...params, date_from: prevRange.from, date_to: prevRange.to },
      });
      return data as {
        repeat_contact_count: number;
        repeat_contact_rate: number;
      };
    },
  });

  const { data: surveys = [], isError: surveysError, refetch: refetchSurveys } = useQuery({
    queryKey: ["cx-surveys", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/interactions", {
        params: { ...params, limit: 100 },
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

  const {
    data: repeatContacts = [],
    isError: repeatContactsError,
    refetch: refetchRepeatContacts,
  } = useQuery({
    queryKey: ["cx-repeat-contacts", dateRange, effectiveFilters],
    queryFn: async () => {
      const { data } = await apiClient.get("/interactions", {
        params: { ...params, repeat_contact: true, limit: 20 },
      });
      const items = (data.items ?? []) as {
        interaction_id: string;
        agent_name?: string;
        queue_name?: string;
        channel?: string;
        disposition_name?: string | null;
        started_at?: string;
      }[];
      return items.map((i) => ({
        interaction_id: i.interaction_id,
        agent: i.agent_name ?? "—",
        queue: i.queue_name ?? "—",
        channel: i.channel ? i.channel.charAt(0).toUpperCase() + i.channel.slice(1) : "—",
        disposition: i.disposition_name ?? "—",
        timestamp: i.started_at ? new Date(i.started_at).toLocaleString() : "—",
      }));
    },
  });

  useEffect(() => setPageTitle("Customer Experience"), [setPageTitle]);

  const csatMin = values.csat_min?.[0] ? Number(values.csat_min[0]) : undefined;
  const filteredSurveys = useMemo(() => {
    if (!csatMin) return surveys;
    return surveys.filter((row) => Number(row.score ?? 0) >= csatMin);
  }, [surveys, csatMin]);

  const slicerConfigs = useMemo(
    () => [
      {
        key: "queue_ids",
        label: "Queue",
        type: "multi-select" as const,
        icon: <PhoneIncoming className="h-3.5 w-3.5" />,
        options: queues.map((q) => ({ value: q.queue_id, label: q.name ?? q.queue_id })),
      },
      {
        key: "channels",
        label: "Channel",
        type: "multi-select" as const,
        icon: <Radio className="h-3.5 w-3.5" />,
        options: [...CHANNEL_OPTIONS],
      },
      {
        key: "connector_ids",
        label: "Connector",
        type: "multi-select" as const,
        icon: <Plug className="h-3.5 w-3.5" />,
        options: connectors.map((c) => ({
          value: c.connector_id,
          label: c.display_name ?? c.platform,
        })),
      },
      {
        key: "csat_min",
        label: "Min CSAT",
        type: "single-select" as const,
        icon: <Star className="h-3.5 w-3.5" />,
        options: [...CSAT_MIN_OPTIONS],
      },
    ],
    [queues, connectors]
  );

  const npsDonutData = useMemo(() => {
    const nps = cx?.nps_breakdown;
    if (!nps) return [];
    const promoterCount = nps.promoter_count ?? nps.promoter_pct ?? 0;
    const passiveCount = nps.passive_count ?? nps.neutral_pct ?? 0;
    const detractorCount = nps.detractor_count ?? nps.detractor_pct ?? 0;
    return [
      {
        label: "Promoters",
        value: promoterCount,
        color: "#16a34a",
        description: "Scores 9–10 — loyal customers likely to recommend you",
      },
      {
        label: "Passives",
        value: passiveCount,
        color: "#d97706",
        description: "Scores 7–8 — satisfied but less enthusiastic",
      },
      {
        label: "Detractors",
        value: detractorCount,
        color: "#dc2626",
        description: "Scores 0–6 — unhappy customers at risk of churn",
      },
    ];
  }, [cx?.nps_breakdown]);

  const repeatCountTrend = useMemo(() => {
    if (!prevCx) return undefined;
    return percentChange(cx?.repeat_contact_count ?? 0, prevCx.repeat_contact_count);
  }, [cx?.repeat_contact_count, prevCx]);

  const repeatRateTrend = useMemo(() => {
    if (!prevCx) return undefined;
    return percentChange(cx?.repeat_contact_rate ?? 0, prevCx.repeat_contact_rate);
  }, [cx?.repeat_contact_rate, prevCx]);

  const repeatByQueueChart = useMemo(
    () =>
      (cx?.repeat_by_queue ?? []).map((row) => ({
        label: row.label,
        value: row.count,
      })),
    [cx?.repeat_by_queue]
  );

  const repeatByChannelChart = useMemo(
    () =>
      (cx?.repeat_by_channel ?? []).map((row) => ({
        label: row.label,
        value: row.count,
      })),
    [cx?.repeat_by_channel]
  );

  if (isError) {
    return <ErrorCard message="Could not load customer experience metrics." onRetry={() => void refetch()} />;
  }

  return (
    <div className="space-y-8">
      <SlicerBar
        slicers={slicerConfigs}
        values={values}
        onChange={setSlicerValue}
        onClear={clearAll}
        className="-mx-5 mb-0 md:-mx-8"
      />

      {hasActiveSlicers && !isLoading && !cx ? (
        <EmptyState
          title="No data for selected filters"
          description="Try adjusting your slicers or clear filters to see results."
        />
      ) : null}

      <div className="grid gap-6 md:grid-cols-3">
        <Card className="flex min-h-[220px] items-center justify-center">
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
        </Card>
        <DonutChart
          title="Net Promoter Score"
          data={npsDonutData}
          centerValue={String(Math.round(cx?.nps_score ?? 0))}
          centerLabel="NPS"
          showPercentLabels
          loading={isLoading}
        />
        <Card>
          <PercentRingChart
            title="Survey Response Rate"
            centerLabel="Response rate"
            value={cx?.survey_response_rate ?? 0}
            loading={isLoading}
          />
        </Card>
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

      <section aria-label="Repeat contact analysis" className="space-y-6">
        <SectionHeader
          title="Repeat Contact Analysis"
          description="Identify customers who contact you repeatedly. Repeat contacts often signal unresolved issues and unnecessary cost."
        />

        <div className="grid gap-4 md:grid-cols-2">
          <KPICard
            title="Repeat Contacts"
            value={cx?.repeat_contact_count ?? 0}
            unit="count"
            loading={isLoading}
            trend={repeatCountTrend}
            trendDirection={trendDirection(repeatCountTrend)}
            trendLabel="vs previous period"
            threshold={{ good: 5, warn: 15, higherIsBetter: false }}
          />
          <KPICard
            title="Repeat Contact Rate"
            value={cx?.repeat_contact_rate ?? 0}
            unit="percent"
            loading={isLoading}
            trend={repeatRateTrend}
            trendDirection={trendDirection(repeatRateTrend)}
            trendLabel="vs previous period"
            threshold={{ good: 5, warn: 12, higherIsBetter: false }}
          />
        </div>

        {repeatTrendError ? (
          <ErrorCard
            message="Could not load repeat contact rate trend."
            onRetry={() => void refetchRepeatTrend()}
          />
        ) : (
          <LineChart
            title="Repeat Contact Rate Trend"
            subtitle={subtitle}
            data={(repeatTrend ?? []).map((p) => ({
              timestamp: p.timestamp,
              value: p.value,
            }))}
            loading={isLoading}
          />
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          <BarChart
            title="Repeat Contacts by Queue"
            subtitle="Top queues by repeat contact volume"
            data={repeatByQueueChart}
            loading={isLoading}
          />
          <BarChart
            title="Repeat Contacts by Channel"
            subtitle="Repeat volume across voice, chat, email, and SMS"
            data={repeatByChannelChart}
            loading={isLoading}
          />
        </div>

        <div>
          <h3 className="section-title mb-3 text-base">Recent Repeat Contacts</h3>
          {repeatContactsError ? (
            <ErrorCard
              message="Could not load repeat contact interactions."
              onRetry={() => void refetchRepeatContacts()}
            />
          ) : (
            <DataTable
              columns={[
                { key: "interaction_id", label: "Interaction ID", sortable: true },
                { key: "agent", label: "Agent", sortable: true },
                { key: "queue", label: "Queue", sortable: true },
                { key: "channel", label: "Channel", sortable: true },
                { key: "disposition", label: "Disposition", sortable: true },
                { key: "timestamp", label: "Timestamp", sortable: true },
              ]}
              data={repeatContacts}
              pagination={false}
              loading={isLoading}
            />
          )}
        </div>
      </section>

      <section aria-label="Recent survey responses">
        <h2 className="section-title mb-3">Recent Survey Responses</h2>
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
            data={filteredSurveys}
            pagination={false}
            loading={isLoading}
          />
        )}
      </section>
    </div>
  );
}
