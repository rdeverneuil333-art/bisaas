"use client";

import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { apiClient } from "@/services/apiClient";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";

type QueueRow = {
  queue_id: string;
  external_id: string;
  name?: string;
  channel: string;
  sla_target_seconds: number;
  sla_target_percent: number;
  short_abandon_seconds: number;
};

type DraftRow = {
  seconds?: string;
  percent?: string;
  shortAbandon?: string;
};

type Props = {
  defaultSlaSeconds?: number;
  defaultSlaPercent?: number;
  defaultShortAbandon?: number;
};

export function QueueSlaTargetsTable({
  defaultSlaSeconds = 20,
  defaultSlaPercent = 80,
  defaultShortAbandon = 10,
}: Props) {
  const qc = useQueryClient();
  const [drafts, setDrafts] = useState<Record<string, DraftRow>>({});
  const [savingId, setSavingId] = useState<string | null>(null);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["admin-queue-sla-targets"],
    queryFn: async () => {
      const { data: res } = await apiClient.get<{ items: QueueRow[] }>("/queues");
      return res.items ?? [];
    },
  });

  const rows = useMemo(() => {
    const items = data ?? [];
    return [...items].sort((a, b) => (a.name ?? a.queue_id).localeCompare(b.name ?? b.queue_id));
  }, [data]);

  const draftFor = (row: QueueRow): DraftRow => drafts[row.queue_id] ?? {};

  const secondsFor = (row: QueueRow) =>
    draftFor(row).seconds ?? String(row.sla_target_seconds ?? defaultSlaSeconds);

  const percentFor = (row: QueueRow) =>
    draftFor(row).percent ?? String(row.sla_target_percent ?? defaultSlaPercent);

  const shortAbandonFor = (row: QueueRow) =>
    draftFor(row).shortAbandon ?? String(row.short_abandon_seconds ?? defaultShortAbandon);

  const updateDraft = (queueId: string, patch: Partial<DraftRow>) => {
    setDrafts((prev) => ({
      ...prev,
      [queueId]: { ...prev[queueId], ...patch },
    }));
  };

  const saveRow = async (row: QueueRow) => {
    const seconds = Number.parseInt(secondsFor(row), 10);
    const percent = Number.parseFloat(percentFor(row));
    const shortAbandon = Number.parseInt(shortAbandonFor(row), 10);

    if (!Number.isFinite(seconds) || seconds < 1 || seconds > 3600) {
      toast.error("SLA target must be between 1 and 3600 seconds.");
      return;
    }
    if (!Number.isFinite(percent) || percent < 1 || percent > 100) {
      toast.error("SLA percent must be between 1 and 100.");
      return;
    }
    if (!Number.isFinite(shortAbandon) || shortAbandon < 1 || shortAbandon > 60) {
      toast.error("Short abandon threshold must be between 1 and 60 seconds.");
      return;
    }

    setSavingId(row.queue_id);
    try {
      await apiClient.put(`/admin/queues/${encodeURIComponent(row.queue_id)}/sla`, {
        sla_target_seconds: seconds,
        sla_target_percent: percent,
        short_abandon_seconds: shortAbandon,
      });
      setDrafts((prev) => {
        const next = { ...prev };
        delete next[row.queue_id];
        return next;
      });
      await qc.invalidateQueries({ queryKey: ["admin-queue-sla-targets"] });
      await qc.invalidateQueries({ queryKey: ["queues"] });
      toast.success(`SLA settings updated for ${row.name ?? row.queue_id}.`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save queue SLA settings.");
    } finally {
      setSavingId(null);
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    );
  }

  if (isError) {
    return (
      <p className="text-sm text-red-600">
        Could not load queues.{" "}
        <button type="button" className="underline" onClick={() => void refetch()}>
          Retry
        </button>
      </p>
    );
  }

  if (rows.length === 0) {
    return (
      <p className="text-sm text-slate-500">
        No queues synced yet. Connect a CCaaS connector and run a sync to populate queues.
      </p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-left text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500 dark:border-slate-700">
            <th className="py-2 pr-4 font-medium">Queue</th>
            <th className="py-2 pr-4 font-medium">Channel</th>
            <th className="py-2 pr-4 font-medium">Target (s)</th>
            <th className="py-2 pr-4 font-medium">Target (%)</th>
            <th className="py-2 pr-4 font-medium">Short abandon (s)</th>
            <th className="py-2 font-medium"> </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.queue_id} className="border-b border-slate-100 dark:border-slate-800">
              <td className="py-3 pr-4 font-medium">{row.name ?? row.queue_id}</td>
              <td className="py-3 pr-4 capitalize text-slate-600 dark:text-slate-400">{row.channel}</td>
              <td className="py-3 pr-4">
                <input
                  type="number"
                  min={1}
                  max={3600}
                  value={secondsFor(row)}
                  onChange={(e) => updateDraft(row.queue_id, { seconds: e.target.value })}
                  className="w-20 rounded border px-2 py-1.5 text-sm dark:bg-slate-800"
                  aria-label={`SLA target seconds for ${row.name ?? row.queue_id}`}
                />
              </td>
              <td className="py-3 pr-4">
                <input
                  type="number"
                  min={1}
                  max={100}
                  step={0.1}
                  value={percentFor(row)}
                  onChange={(e) => updateDraft(row.queue_id, { percent: e.target.value })}
                  className="w-20 rounded border px-2 py-1.5 text-sm dark:bg-slate-800"
                  aria-label={`SLA target percent for ${row.name ?? row.queue_id}`}
                />
              </td>
              <td className="py-3 pr-4">
                <input
                  type="number"
                  min={1}
                  max={60}
                  value={shortAbandonFor(row)}
                  onChange={(e) => updateDraft(row.queue_id, { shortAbandon: e.target.value })}
                  className="w-20 rounded border px-2 py-1.5 text-sm dark:bg-slate-800"
                  aria-label={`Short abandon seconds for ${row.name ?? row.queue_id}`}
                />
              </td>
              <td className="py-3">
                <Button
                  type="button"
                  size="sm"
                  disabled={savingId === row.queue_id}
                  onClick={() => void saveRow(row)}
                >
                  {savingId === row.queue_id ? "Saving…" : "Save"}
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
