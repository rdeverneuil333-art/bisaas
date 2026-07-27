"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Download, Upload } from "lucide-react";
import { useRouter } from "next/navigation";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Modal } from "@/components/ui/Modal";
import { SectionHeader } from "@/components/ui/SectionHeader";

type DispositionRow = {
  disposition_id: string;
  name: string;
  category?: string | null;
  display_order: number;
  is_active: boolean;
};

type ImportResult = {
  created: number;
  updated: number;
  skipped: number;
  total_rows: number;
  errors: { row: number; message: string }[];
};

export default function DispositionsAdminPage() {
  const router = useRouter();
  const role = useAuthStore((s) => s.user?.role);
  const qc = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState<ImportResult | null>(null);
  const [editing, setEditing] = useState<DispositionRow | null>(null);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [displayOrder, setDisplayOrder] = useState(0);
  const [dispositionToDeactivate, setDispositionToDeactivate] = useState<DispositionRow | null>(null);
  const [deactivating, setDeactivating] = useState(false);

  useEffect(() => {
    if (role && role !== "admin") router.replace("/dashboard");
  }, [role, router]);

  const { data: items = [], isLoading, isError, refetch } = useQuery({
    queryKey: ["admin-dispositions"],
    queryFn: async () => {
      const { data } = await apiClient.get("/admin/dispositions");
      return (data.items ?? []) as DispositionRow[];
    },
  });

  const activeItems = items.filter((d) => d.is_active);

  const openCreate = () => {
    setEditing(null);
    setName("");
    setCategory("");
    setDisplayOrder(0);
    setModalOpen(true);
  };

  const openEdit = (row: DispositionRow) => {
    setEditing(row);
    setName(row.name);
    setCategory(row.category ?? "");
    setDisplayOrder(row.display_order ?? 0);
    setModalOpen(true);
  };

  const save = async () => {
    if (!name.trim()) {
      toast.error("Name is required.");
      return;
    }
    try {
      if (editing) {
        await apiClient.put(`/admin/dispositions/${editing.disposition_id}`, {
          name: name.trim(),
          category: category.trim() || null,
          display_order: displayOrder,
        });
        toast.success("Disposition updated.");
      } else {
        const externalId = `manual-${name.trim().toLowerCase().replace(/\s+/g, "-")}-${Date.now()}`;
        await apiClient.post("/admin/dispositions", {
          external_id: externalId,
          name: name.trim(),
          category: category.trim() || null,
          display_order: displayOrder,
        });
        toast.success("Disposition created.");
      }
      setModalOpen(false);
      void qc.invalidateQueries({ queryKey: ["admin-dispositions"] });
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save disposition.");
    }
  };

  const deactivate = async (row: DispositionRow) => {
    setDeactivating(true);
    try {
      await apiClient.delete(`/admin/dispositions/${row.disposition_id}`);
      toast.success("Disposition deactivated.");
      void qc.invalidateQueries({ queryKey: ["admin-dispositions"] });
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not deactivate disposition.");
    } finally {
      setDeactivating(false);
      setDispositionToDeactivate(null);
    }
  };

  const downloadTemplate = async () => {
    try {
      const res = await apiClient.get("/admin/dispositions/import/template", {
        responseType: "blob",
      });
      const blob = res.data as Blob;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "disposition_codes_template.csv";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not download template.");
    }
  };

  const handleImportFile = async (file: File) => {
    if (!file.name.toLowerCase().endsWith(".csv")) {
      toast.error("Please select a .csv file.");
      return;
    }
    setImporting(true);
    setImportResult(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const { data } = await apiClient.post<ImportResult>("/admin/dispositions/import", formData);
      setImportResult(data);
      void qc.invalidateQueries({ queryKey: ["admin-dispositions"] });
      const summary = `${data.created} created, ${data.updated} updated`;
      if (data.errors.length > 0) {
        toast.error(`Import finished with ${data.errors.length} row error(s). ${summary}`);
      } else {
        toast.success(`Import complete. ${summary}.`);
      }
    } catch (e) {
      const message =
        e && typeof e === "object" && "response" in e
          ? String((e as { response?: { data?: { detail?: string } } }).response?.data?.detail ?? "Import failed.")
          : e instanceof Error
            ? e.message
            : "Import failed.";
      toast.error(message);
    } finally {
      setImporting(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  if (isError) {
    return (
      <div className="p-6">
        <ErrorCard message="Could not load disposition codes." onRetry={() => void refetch()} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <SectionHeader
        title="Disposition Codes"
        description="Manage outcome codes for reporting, outbound conversions, and disposition analytics."
        action={
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => void downloadTemplate()} className="gap-1.5">
              <Download className="h-4 w-4" />
              Template
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={importing}
              onClick={() => fileInputRef.current?.click()}
              className="gap-1.5"
            >
              <Upload className="h-4 w-4" />
              {importing ? "Importing…" : "Import CSV"}
            </Button>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void handleImportFile(file);
              }}
            />
            <Button size="sm" onClick={openCreate}>
              Add Disposition
            </Button>
          </div>
        }
      />

      <Card className="text-sm text-slate-600 dark:text-slate-400">
        <p className="font-medium text-slate-800 dark:text-slate-200">CSV import format</p>
        <p className="mt-1">
          Required column: <code className="rounded bg-slate-100 px-1 dark:bg-brand-900">name</code>. Optional:{" "}
          <code className="rounded bg-slate-100 px-1 dark:bg-brand-900">external_id</code>,{" "}
          <code className="rounded bg-slate-100 px-1 dark:bg-brand-900">category</code>,{" "}
          <code className="rounded bg-slate-100 px-1 dark:bg-brand-900">display_order</code>,{" "}
          <code className="rounded bg-slate-100 px-1 dark:bg-brand-900">is_active</code>.
          Existing codes match by <code className="rounded bg-slate-100 px-1 dark:bg-brand-900">external_id</code> or
          name and are updated on re-import.
        </p>
      </Card>

      {importResult && (
        <Card>
          <h3 className="section-title text-base">Last import result</h3>
          <p className="section-subtitle mt-1">
            {importResult.created} created · {importResult.updated} updated · {importResult.errors.length} errors
          </p>
          {importResult.errors.length > 0 && (
            <ul className="mt-3 max-h-40 space-y-1 overflow-y-auto text-sm text-critical">
              {importResult.errors.map((err) => (
                <li key={`${err.row}-${err.message}`}>
                  Row {err.row}: {err.message}
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      <DataTable
        columns={[
          { key: "name", label: "Name", sortable: true },
          { key: "category", label: "Category", sortable: true, render: (r) => String(r.category ?? "—") },
          { key: "display_order", label: "Display Order", sortable: true },
          {
            key: "is_active",
            label: "Active",
            render: (r) => (r.is_active ? "Yes" : "No"),
          },
          {
            key: "actions",
            label: "Actions",
            render: (r) => (
              <div className="flex gap-2">
                <button type="button" className="text-sm font-medium text-brand-600" onClick={() => openEdit(r as DispositionRow)}>
                  Edit
                </button>
                <button
                  type="button"
                  className="text-sm font-medium text-critical"
                  onClick={() => setDispositionToDeactivate(r as DispositionRow)}
                >
                  Deactivate
                </button>
              </div>
            ),
          },
        ]}
        data={activeItems}
        loading={isLoading}
        pagination={false}
      />

      <ConfirmDialog
        open={dispositionToDeactivate !== null}
        title="Deactivate disposition"
        description={
          dispositionToDeactivate
            ? `Deactivate "${dispositionToDeactivate.name}"? It will no longer appear in reports.`
            : "This disposition will no longer appear in reports."
        }
        confirmLabel="Deactivate"
        loading={deactivating}
        onConfirm={() => dispositionToDeactivate && void deactivate(dispositionToDeactivate)}
        onCancel={() => setDispositionToDeactivate(null)}
      />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? "Edit Disposition" : "Add Disposition"}
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button onClick={() => void save()}>Save</Button>
          </>
        }
      >
        <div className="space-y-4 text-sm">
          <div>
            <label className="font-medium text-slate-700 dark:text-slate-300">Name</label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="input-field mt-1.5"
              aria-label="Disposition name"
              required
            />
          </div>
          <div>
            <label className="font-medium text-slate-700 dark:text-slate-300">Category</label>
            <input
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="input-field mt-1.5"
              placeholder="e.g. service, conversion, callback"
              aria-label="Category"
            />
          </div>
          <div>
            <label className="font-medium text-slate-700 dark:text-slate-300">Display Order</label>
            <input
              type="number"
              value={displayOrder}
              onChange={(e) => setDisplayOrder(Number(e.target.value) || 0)}
              className="input-field mt-1.5"
              aria-label="Display order"
            />
          </div>
        </div>
      </Modal>
    </div>
  );
}
