"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { AxiosError } from "axios";
import { Plus, RefreshCw, Building2, Tag, History, Loader2 } from "lucide-react";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Modal } from "@/components/ui/Modal";

function extractApiErrorMessage(error: unknown): string {
  if (error instanceof AxiosError) {
    const data = error.response?.data as
      | { detail?: string; message?: string }
      | undefined;
    if (typeof data?.detail === "string") return data.detail;
    if (typeof data?.message === "string") return data.message;
    return error.message;
  }
  return error instanceof Error ? error.message : "Connector test failed";
}

type CredentialField = { key: string; label: string; secret?: boolean; placeholder?: string };

// Fields each implemented platform needs (matches backend/connectors/*).
const CREDENTIAL_FIELDS: Record<string, CredentialField[]> = {
  aircall: [{ key: "api_key", label: "API key", secret: true }],
  amazon_connect: [
    { key: "access_key_id", label: "Access key ID" },
    { key: "secret_access_key", label: "Secret access key", secret: true },
    { key: "region", label: "Region", placeholder: "e.g. eu-west-2" },
    { key: "instance_id", label: "Instance ID" },
  ],
};

function SyncStatusBadge({ syncStatus }: { syncStatus: unknown }) {
  if (syncStatus == null) {
    return (
      <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-700 dark:text-slate-300">
        Never synced
      </span>
    );
  }

  const status = String(syncStatus);
  if (status === "synced" || status === "ok") {
    return (
      <span className="rounded-full bg-good/20 px-2 py-0.5 text-xs text-good">
        Synced
      </span>
    );
  }

  if (status.startsWith("error")) {
    const errorMessage = status.replace(/^error:\s*/i, "").trim();
    return (
      <div className="text-right">
        <span
          className="rounded-full bg-critical/20 px-2 py-0.5 text-xs text-critical"
          title={errorMessage || undefined}
        >
          Error
        </span>
        {errorMessage ? (
          <p className="mt-1 max-w-xs text-xs text-critical" title={errorMessage}>
            {errorMessage}
          </p>
        ) : null}
      </div>
    );
  }

  if (status === "not_synced") {
    return (
      <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-700 dark:text-slate-300">
        Never synced
      </span>
    );
  }

  return (
    <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-700 dark:text-slate-300">
      Never synced
    </span>
  );
}

export default function ConnectorsAdminPage() {
  const router = useRouter();
  const role = useAuthStore((s) => s.user?.role);
  const qc = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Record<string, unknown> | null>(null);
  const [platform, setPlatform] = useState("aircall");
  const [displayName, setDisplayName] = useState("");
  const [credentials, setCredentials] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [backfillOpen, setBackfillOpen] = useState(false);
  const [backfillConnectorId, setBackfillConnectorId] = useState<string | null>(null);
  const [backfillFrom, setBackfillFrom] = useState("");
  const [backfillTo, setBackfillTo] = useState("");
  const [backfilling, setBackfilling] = useState(false);
  const [testingConnectorId, setTestingConnectorId] = useState<string | null>(null);
  const [connectorToDeactivate, setConnectorToDeactivate] = useState<string | null>(null);
  const [deactivating, setDeactivating] = useState(false);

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
    setCredentials({});
    setModalOpen(true);
  };

  const openEdit = (c: Record<string, unknown>) => {
    setEditing(c);
    setPlatform(String(c.platform));
    setDisplayName(String(c.display_name ?? c.platform));
    setCredentials({});
    setModalOpen(true);
  };

  const testAndSave = async () => {
    setSaving(true);
    try {
      if (editing?.connector_id) {
        await apiClient.put(`/connectors/${editing.connector_id}`, {
          display_name: displayName || platform,
        });
        const { data } = await apiClient.post(`/connectors/${editing.connector_id}/test`);
        if (data?.success === false) {
          toast.error(data.message ?? data.detail ?? "Connector test failed");
          return;
        }
      } else {
        const fields = CREDENTIAL_FIELDS[platform] ?? [];
        const creds = Object.fromEntries(fields.map((f) => [f.key, (credentials[f.key] ?? "").trim()]));
        const missing = fields.filter((f) => !creds[f.key]).map((f) => f.label);
        if (missing.length) {
          toast.error(`Enter ${missing.join(", ")}`);
          return;
        }
        // Test first: nothing is saved unless the provider accepts the credentials.
        await apiClient.post("/connectors/test", { platform, credentials: creds });
        const { data: created } = await apiClient.post("/connectors", {
          platform,
          display_name: displayName || platform,
          credentials: creds,
        });
        void qc.invalidateQueries({ queryKey: ["connectors-admin"] });
        try {
          await apiClient.post(`/connectors/${created.connector_id}/sync`);
        } catch {
          setModalOpen(false);
          toast.error("Connector saved, but the first sync failed. Use Sync Now to retry.");
          return;
        }
      }
      setModalOpen(false);
      void qc.invalidateQueries({ queryKey: ["connectors-admin"] });
    } catch (error) {
      toast.error(extractApiErrorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  const deactivate = async (connectorId: string) => {
    setDeactivating(true);
    try {
      await apiClient.delete(`/connectors/${connectorId}`);
      void qc.invalidateQueries({ queryKey: ["connectors-admin"] });
    } finally {
      setDeactivating(false);
      setConnectorToDeactivate(null);
    }
  };

  const testConnector = async (connectorId: string) => {
    setTestingConnectorId(connectorId);
    try {
      const { data } = await apiClient.post<{
        status?: string;
        latency_ms?: number;
        message?: string;
      }>(`/connectors/${connectorId}/test`);
      if (data?.status === "ok") {
        const latencyNote =
          typeof data.latency_ms === "number" ? ` (${data.latency_ms}ms)` : "";
        toast.success(`Connection test passed${latencyNote}`);
      } else {
        toast.error(data?.message ?? "Connector test failed");
      }
    } catch (error) {
      toast.error(extractApiErrorMessage(error));
    } finally {
      setTestingConnectorId(null);
    }
  };

  const syncDispositions = async () => {
    try {
      const { data } = await apiClient.post("/admin/dispositions/sync");
      toast.success(`Synced ${data.synced ?? 0} disposition codes.`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Disposition sync failed.");
    }
  };

  const openBackfill = (connectorId: string) => {
    setBackfillConnectorId(connectorId);
    setBackfillFrom("");
    setBackfillTo("");
    setBackfillOpen(true);
  };

  const runBackfill = async () => {
    if (!backfillConnectorId || !backfillFrom || !backfillTo) {
      toast.error("Select both from and to dates.");
      return;
    }
    const fromDate = new Date(backfillFrom);
    fromDate.setHours(0, 0, 0, 0);
    const toDate = new Date(backfillTo);
    toDate.setHours(23, 59, 59, 999);
    if (fromDate > toDate) {
      toast.error("From date must be before to date.");
      return;
    }

    setBackfilling(true);
    try {
      const { data } = await apiClient.post(`/connectors/${backfillConnectorId}/backfill`, {
        since: fromDate.toISOString(),
        until: toDate.toISOString(),
      });
      toast.success(`Backfill complete: ${data?.processed ?? 0} contacts imported.`);
      setBackfillOpen(false);
      void qc.invalidateQueries({ queryKey: ["connectors-admin"] });
    } catch (error) {
      toast.error(extractApiErrorMessage(error));
    } finally {
      setBackfilling(false);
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
          {connectors.map((c: Record<string, unknown>) => {
            const isInactive = c.is_active === false;
            return (
            <div
              key={String(c.connector_id)}
              className={`rounded-lg border p-4 ${isInactive ? "opacity-50" : ""}`}
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-semibold capitalize">{String(c.platform)}</p>
                    {isInactive ? (
                      <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-700 dark:text-slate-300">
                        Inactive
                      </span>
                    ) : null}
                  </div>
                  <p className="text-sm text-slate-500">{String(c.display_name ?? "")}</p>
                  <p className="mt-1 text-xs text-slate-400">
                    Last sync: {c.last_sync_at ? String(c.last_sync_at) : "Never"}
                  </p>
                </div>
                <SyncStatusBadge syncStatus={c.sync_status} />
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  className="flex items-center gap-1 text-sm text-brand-600 disabled:opacity-60"
                  disabled={testingConnectorId === String(c.connector_id)}
                  onClick={() => void testConnector(String(c.connector_id))}
                >
                  {testingConnectorId === String(c.connector_id) ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : null}
                  Test Connection
                </button>
                <button type="button" className="text-sm text-brand-600" onClick={() => openEdit(c)}>
                  Edit
                </button>
                <button
                  type="button"
                  className="text-sm text-critical"
                  onClick={() => setConnectorToDeactivate(String(c.connector_id))}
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
                {role === "admin" ? (
                  <button
                    type="button"
                    className="flex items-center gap-1 text-sm"
                    onClick={() => openBackfill(String(c.connector_id))}
                  >
                    <History className="h-3 w-3" /> Backfill
                  </button>
                ) : null}
              </div>
            </div>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={connectorToDeactivate !== null}
        title="Deactivate connector"
        description="Deactivate this connector? Sync and reporting for this source will stop."
        confirmLabel="Deactivate"
        loading={deactivating}
        onConfirm={() => connectorToDeactivate && void deactivate(connectorToDeactivate)}
        onCancel={() => setConnectorToDeactivate(null)}
      />

      <Modal
        open={backfillOpen}
        onClose={() => setBackfillOpen(false)}
        title="Backfill Historical Data"
        description="Import historical interactions for the selected date range."
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setBackfillOpen(false)} disabled={backfilling}>
              Cancel
            </Button>
            <Button onClick={() => void runBackfill()} disabled={backfilling}>
              {backfilling ? "Starting…" : "Start Backfill"}
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <label className="block text-sm">
            <span className="font-medium text-slate-700 dark:text-slate-300">From date</span>
            <input
              type="date"
              value={backfillFrom}
              onChange={(e) => setBackfillFrom(e.target.value)}
              className="input-field mt-1.5"
              aria-label="Backfill from date"
            />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-slate-700 dark:text-slate-300">To date</span>
            <input
              type="date"
              value={backfillTo}
              onChange={(e) => setBackfillTo(e.target.value)}
              className="input-field mt-1.5"
              aria-label="Backfill to date"
            />
          </label>
        </div>
      </Modal>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? "Edit Connector" : "Add Connector"}
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button onClick={() => void testAndSave()} disabled={saving}>
              {saving ? "Testing…" : "Test & Save"}
            </Button>
          </>
        }
      >
        <ol className="space-y-4 text-sm">
          <li>
            <label className="font-medium text-slate-700 dark:text-slate-300">Platform</label>
            <select
              value={platform}
              onChange={(e) => {
                setPlatform(e.target.value);
                setCredentials({});
              }}
              disabled={Boolean(editing)}
              className="input-field mt-1.5"
              aria-label="Select platform"
            >
              <option value="aircall">Aircall</option>
              <option value="amazon_connect">Amazon Connect</option>
            </select>
          </li>
          <li>
            <label className="font-medium text-slate-700 dark:text-slate-300">Display name</label>
            <input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="input-field mt-1.5"
              aria-label="Display name"
            />
          </li>
          {!editing &&
            (CREDENTIAL_FIELDS[platform] ?? []).map((field) => (
              <li key={field.key}>
                <label className="font-medium text-slate-700 dark:text-slate-300">{field.label}</label>
                <input
                  type={field.secret ? "password" : "text"}
                  value={credentials[field.key] ?? ""}
                  onChange={(e) => setCredentials((c) => ({ ...c, [field.key]: e.target.value }))}
                  placeholder={field.placeholder ?? field.label}
                  autoComplete="off"
                  className="input-field mt-1.5"
                  aria-label={field.label}
                />
              </li>
            ))}
        </ol>
      </Modal>
    </div>
  );
}
