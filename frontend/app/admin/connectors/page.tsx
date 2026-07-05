"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Plus, RefreshCw, Building2, Tag } from "lucide-react";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";
import { useRouter } from "next/navigation";

export default function ConnectorsAdminPage() {
  const router = useRouter();
  const role = useAuthStore((s) => s.user?.role);
  const qc = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Record<string, unknown> | null>(null);
  const [platform, setPlatform] = useState("aircall");
  const [displayName, setDisplayName] = useState("");
  const [apiKey, setApiKey] = useState("");

  useEffect(() => {
    if (role && role !== "admin") router.replace("/dashboard");
  }, [role, router]);

  const { data: connectors = [], isLoading } = useQuery({
    queryKey: ["connectors-admin"],
    queryFn: async () => {
      const { data } = await apiClient.get("/connectors");
      return data.items ?? [];
    },
  });

  const openCreate = () => {
    setEditing(null);
    setPlatform("aircall");
    setDisplayName("");
    setApiKey("");
    setModalOpen(true);
  };

  const openEdit = (c: Record<string, unknown>) => {
    setEditing(c);
    setPlatform(String(c.platform));
    setDisplayName(String(c.display_name ?? c.platform));
    setApiKey("");
    setModalOpen(true);
  };

  const testAndSave = async () => {
    if (editing?.connector_id) {
      await apiClient.put(`/connectors/${editing.connector_id}`, {
        display_name: displayName || platform,
      });
      await apiClient.post(`/connectors/${editing.connector_id}/test`);
    } else {
      const { data: created } = await apiClient.post("/connectors", {
        platform,
        display_name: displayName || platform,
        credentials: { api_key: apiKey },
      });
      await apiClient.post(`/connectors/${created.connector_id}/test`);
      await apiClient.post(`/connectors/${created.connector_id}/sync`);
    }
    setModalOpen(false);
    void qc.invalidateQueries({ queryKey: ["connectors-admin"] });
  };

  const deactivate = async (connectorId: string) => {
    if (!confirm("Deactivate this connector?")) return;
    await apiClient.delete(`/connectors/${connectorId}`);
    void qc.invalidateQueries({ queryKey: ["connectors-admin"] });
  };

  const syncDispositions = async () => {
    try {
      const { data } = await apiClient.post("/admin/dispositions/sync");
      toast.success(`Synced ${data.synced ?? 0} disposition codes.`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Disposition sync failed.");
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">Connector Management</h1>
        <div className="flex items-center gap-2">
          <Link
            href="/admin/business-units"
            className="flex items-center gap-1 rounded-lg border px-3 py-2 text-sm hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <Building2 className="h-4 w-4" /> Business Units
          </Link>
        <button
          type="button"
          onClick={openCreate}
          className="flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-white"
          aria-label="Add connector"
        >
          <Plus className="h-4 w-4" /> Add Connector
        </button>
        </div>
      </div>

      {isLoading ? (
        <p>Loading connectors…</p>
      ) : (
        <div className="grid gap-4">
          {connectors.map((c: Record<string, unknown>) => (
            <div key={String(c.connector_id)} className="rounded-lg border p-4">
              <div className="flex items-start justify-between">
                <div>
                  <p className="font-semibold capitalize">{String(c.platform)}</p>
                  <p className="text-sm text-slate-500">{String(c.display_name ?? "")}</p>
                  <p className="mt-1 text-xs text-slate-400">
                    Last sync: {c.last_sync_at ? String(c.last_sync_at) : "Never"}
                  </p>
                </div>
                <span
                  className={`rounded-full px-2 py-0.5 text-xs ${
                    c.sync_status === "error"
                      ? "bg-critical/20 text-critical"
                      : c.sync_status === "syncing"
                        ? "bg-warn/20 text-warn"
                        : "bg-good/20 text-good"
                  }`}
                >
                  {String(c.sync_status ?? "Active")}
                </span>
              </div>
              <div className="mt-3 flex gap-2">
                <button type="button" className="text-sm text-brand-600" onClick={() => openEdit(c)}>
                  Edit
                </button>
                <button
                  type="button"
                  className="text-sm text-critical"
                  onClick={() => void deactivate(String(c.connector_id))}
                >
                  Deactivate
                </button>
                <button
                  type="button"
                  className="flex items-center gap-1 text-sm"
                  onClick={() => void syncDispositions()}
                >
                  <Tag className="h-3 w-3" /> Sync Dispositions
                </button>
                <button
                  type="button"
                  className="flex items-center gap-1 text-sm"
                  onClick={() =>
                    void apiClient.post(`/connectors/${c.connector_id}/sync`)
                  }
                >
                  <RefreshCw className="h-3 w-3" /> Sync Now
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 dark:bg-slate-900" role="dialog">
            <h2 className="text-lg font-semibold">{editing ? "Edit Connector" : "Add Connector"}</h2>
            <ol className="mt-4 space-y-4 text-sm">
              <li>
                <label className="font-medium">Platform</label>
                <select
                  value={platform}
                  onChange={(e) => setPlatform(e.target.value)}
                  className="mt-1 w-full rounded border px-3 py-2 dark:bg-slate-800"
                  aria-label="Select platform"
                >
                  <option value="aircall">Aircall</option>
                  <option value="amazon_connect">Amazon Connect</option>
                  <option value="more">More coming soon</option>
                </select>
              </li>
              <li>
                <label className="font-medium">Display name</label>
                <input
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  className="mt-1 w-full rounded border px-3 py-2 dark:bg-slate-800"
                  aria-label="Display name"
                />
              </li>
              {!editing && (
                <li>
                  <label className="font-medium">Credentials</label>
                  <input
                    type="password"
                    value={apiKey}
                    onChange={(e) => setApiKey(e.target.value)}
                    placeholder="API key"
                    className="mt-1 w-full rounded border px-3 py-2 dark:bg-slate-800"
                    aria-label="API key"
                  />
                </li>
              )}
            </ol>
            <div className="mt-6 flex justify-end gap-2">
              <button type="button" onClick={() => setModalOpen(false)} className="rounded border px-4 py-2 text-sm">
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void testAndSave()}
                className="rounded bg-brand-600 px-4 py-2 text-sm text-white"
              >
                Test & Save
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
