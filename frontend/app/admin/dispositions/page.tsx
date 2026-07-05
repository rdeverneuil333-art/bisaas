"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";
import { useRouter } from "next/navigation";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";

type DispositionRow = {
  disposition_id: string;
  name: string;
  category?: string | null;
  display_order: number;
  is_active: boolean;
};

export default function DispositionsAdminPage() {
  const router = useRouter();
  const role = useAuthStore((s) => s.user?.role);
  const qc = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<DispositionRow | null>(null);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [displayOrder, setDisplayOrder] = useState(0);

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
    if (!confirm(`Deactivate "${row.name}"?`)) return;
    try {
      await apiClient.delete(`/admin/dispositions/${row.disposition_id}`);
      toast.success("Disposition deactivated.");
      void qc.invalidateQueries({ queryKey: ["admin-dispositions"] });
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not deactivate disposition.");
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
    <div className="mx-auto max-w-5xl space-y-6 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Disposition Codes</h1>
        <button
          type="button"
          onClick={openCreate}
          className="rounded-lg bg-brand-600 px-4 py-2 text-white"
          aria-label="Add disposition"
        >
          Add Disposition
        </button>
      </div>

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
                <button type="button" className="text-sm text-brand-600" onClick={() => openEdit(r as DispositionRow)}>
                  Edit
                </button>
                <button
                  type="button"
                  className="text-sm text-critical"
                  onClick={() => void deactivate(r as DispositionRow)}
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

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 dark:bg-slate-900" role="dialog">
            <h2 className="text-lg font-semibold">{editing ? "Edit Disposition" : "Add Disposition"}</h2>
            <div className="mt-4 space-y-4 text-sm">
              <div>
                <label className="font-medium">Name</label>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 w-full rounded border px-3 py-2 dark:bg-slate-800"
                  aria-label="Disposition name"
                  required
                />
              </div>
              <div>
                <label className="font-medium">Category</label>
                <input
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="mt-1 w-full rounded border px-3 py-2 dark:bg-slate-800"
                  aria-label="Category"
                />
              </div>
              <div>
                <label className="font-medium">Display Order</label>
                <input
                  type="number"
                  value={displayOrder}
                  onChange={(e) => setDisplayOrder(Number(e.target.value) || 0)}
                  className="mt-1 w-full rounded border px-3 py-2 dark:bg-slate-800"
                  aria-label="Display order"
                />
              </div>
            </div>
            <div className="mt-6 flex justify-end gap-2">
              <button type="button" onClick={() => setModalOpen(false)} className="rounded border px-4 py-2 text-sm">
                Cancel
              </button>
              <button type="button" onClick={() => void save()} className="rounded bg-brand-600 px-4 py-2 text-sm text-white">
                Save
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
