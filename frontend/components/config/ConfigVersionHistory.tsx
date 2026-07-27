"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { History, Loader2, RotateCcw } from "lucide-react";
import { apiClient } from "@/services/apiClient";
import { Button } from "@/components/ui/Button";
import { GlassCard } from "@/components/ui/GlassCard";

export type ConfigRevision = {
  revision_id: string;
  version_number: number;
  name: string;
  description?: string | null;
  change_note?: string | null;
  created_at?: string | null;
};

type Props = {
  resourceType: "reports" | "dashboards";
  resourceId: string | null;
  onRestored?: () => void;
  canRestore?: boolean;
};

export function ConfigVersionHistory({
  resourceType,
  resourceId,
  onRestored,
  canRestore = true,
}: Props) {
  const qc = useQueryClient();
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["config-versions", resourceType, resourceId],
    enabled: Boolean(resourceId),
    queryFn: async () => {
      const { data: response } = await apiClient.get<{ items: ConfigRevision[] }>(
        `/${resourceType}/${resourceId}/versions`
      );
      return response.items;
    },
  });

  const restoreVersion = async (versionNumber: number) => {
    if (!resourceId) return;
    try {
      await apiClient.post(`/${resourceType}/${resourceId}/versions/${versionNumber}/restore`);
      toast.success(`Restored version ${versionNumber}`);
      void qc.invalidateQueries({ queryKey: ["config-versions", resourceType, resourceId] });
      if (resourceType === "reports") {
        void qc.invalidateQueries({ queryKey: ["saved-reports"] });
      } else {
        void qc.invalidateQueries({ queryKey: ["saved-dashboards"] });
      }
      onRestored?.();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not restore version");
    }
  };

  if (!resourceId) {
    return null;
  }

  return (
    <GlassCard className="space-y-3">
      <div className="flex items-center gap-2">
        <History className="h-4 w-4 text-slate-500" />
        <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-100">Version history</h3>
      </div>
      {isLoading && (
        <div className="flex items-center gap-2 text-sm text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading versions…
        </div>
      )}
      {isError && (
        <div className="flex items-center gap-2 text-sm text-slate-500">
          <span>Could not load version history.</span>
          <Button variant="secondary" size="sm" onClick={() => void refetch()}>
            Retry
          </Button>
        </div>
      )}
      {!isLoading && !isError && (data?.length ?? 0) === 0 && (
        <p className="text-sm text-slate-500">No saved versions yet. Save changes to create the first version.</p>
      )}
      {!isLoading && !isError && (data?.length ?? 0) > 0 && (
        <ul className="max-h-56 space-y-2 overflow-y-auto">
          {data!.map((item) => (
            <li
              key={item.revision_id}
              className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-700"
            >
              <div className="min-w-0">
                <p className="text-sm font-medium text-slate-800 dark:text-slate-100">
                  v{item.version_number} · {item.name}
                </p>
                <p className="text-xs text-slate-500">
                  {item.change_note ?? "Saved"}
                  {item.created_at ? ` · ${new Date(item.created_at).toLocaleString()}` : ""}
                </p>
              </div>
              {canRestore && (
                <Button
                  variant="secondary"
                  size="sm"
                  className="shrink-0 gap-1"
                  onClick={() => void restoreVersion(item.version_number)}
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Restore
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </GlassCard>
  );
}
