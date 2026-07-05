"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Pencil, Ban } from "lucide-react";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";
import { useRouter } from "next/navigation";
import { ErrorCard } from "@/components/ui/ErrorCard";

type BuNode = {
  bu_id: string;
  name: string;
  description?: string;
  parent_bu_id?: string | null;
  is_active: boolean;
  children?: BuNode[];
};

function flattenBUs(nodes: BuNode[], depth = 0): { node: BuNode; depth: number }[] {
  const out: { node: BuNode; depth: number }[] = [];
  for (const n of nodes) {
    out.push({ node: n, depth });
    if (n.children?.length) out.push(...flattenBUs(n.children, depth + 1));
  }
  return out;
}

export default function BusinessUnitsAdminPage() {
  const router = useRouter();
  const role = useAuthStore((s) => s.user?.role);
  const qc = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [editBu, setEditBu] = useState<BuNode | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [parentBuId, setParentBuId] = useState("");

  useEffect(() => {
    if (role && role !== "admin") router.replace("/dashboard");
  }, [role, router]);

  const { data: tree = [], isLoading, isError, refetch } = useQuery({
    queryKey: ["admin-business-units"],
    queryFn: async () => {
      const { data } = await apiClient.get("/admin/business-units");
      return (data.items ?? []) as BuNode[];
    },
  });

  const flat = flattenBUs(tree);

  const openCreate = () => {
    setEditBu(null);
    setName("");
    setDescription("");
    setParentBuId("");
    setModalOpen(true);
  };

  const openEdit = (bu: BuNode) => {
    setEditBu(bu);
    setName(bu.name);
    setDescription(bu.description ?? "");
    setParentBuId(bu.parent_bu_id ?? "");
    setModalOpen(true);
  };

  const save = async () => {
    if (editBu) {
      await apiClient.put(`/admin/business-units/${editBu.bu_id}`, {
        name,
        description: description || null,
        parent_bu_id: parentBuId || null,
      });
    } else {
      await apiClient.post("/admin/business-units", {
        name,
        description: description || null,
        parent_bu_id: parentBuId || null,
      });
    }
    setModalOpen(false);
    void qc.invalidateQueries({ queryKey: ["admin-business-units"] });
  };

  const deactivate = async (buId: string) => {
    if (!confirm("Deactivate this business unit?")) return;
    await apiClient.delete(`/admin/business-units/${buId}`);
    void qc.invalidateQueries({ queryKey: ["admin-business-units"] });
  };

  if (isError) {
    return (
      <div className="p-6">
        <ErrorCard message="Could not load business units." onRetry={() => void refetch()} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Business Units</h1>
        <button
          type="button"
          onClick={openCreate}
          className="flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-white"
        >
          <Plus className="h-4 w-4" /> Add BU
        </button>
      </div>

      {isLoading ? (
        <p className="text-slate-500">Loading hierarchy…</p>
      ) : flat.length === 0 ? (
        <p className="text-slate-500">No business units yet. Create your first BU.</p>
      ) : (
        <ul className="space-y-1 rounded-lg border">
          {flat.map(({ node, depth }) => (
            <li
              key={node.bu_id}
              className="flex items-center justify-between border-b px-4 py-3 last:border-b-0"
              style={{ paddingLeft: `${16 + depth * 20}px` }}
            >
              <div>
                <p className="font-medium">
                  {node.name}
                  {!node.is_active && (
                    <span className="ml-2 text-xs text-slate-400">(inactive)</span>
                  )}
                </p>
                {node.description && (
                  <p className="text-xs text-slate-500">{node.description}</p>
                )}
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => openEdit(node)}
                  className="rounded p-1 hover:bg-slate-100 dark:hover:bg-slate-800"
                  aria-label={`Edit ${node.name}`}
                >
                  <Pencil className="h-4 w-4" />
                </button>
                {node.is_active && (
                  <button
                    type="button"
                    onClick={() => void deactivate(node.bu_id)}
                    className="rounded p-1 text-critical hover:bg-slate-100"
                    aria-label={`Deactivate ${node.name}`}
                  >
                    <Ban className="h-4 w-4" />
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 dark:bg-slate-900" role="dialog">
            <h2 className="text-lg font-semibold">{editBu ? "Edit BU" : "Add Business Unit"}</h2>
            <label className="mt-4 block text-sm">
              Name
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="mt-1 w-full rounded border px-3 py-2 dark:bg-slate-800"
              />
            </label>
            <label className="mt-3 block text-sm">
              Description
              <input
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="mt-1 w-full rounded border px-3 py-2 dark:bg-slate-800"
              />
            </label>
            <label className="mt-3 block text-sm">
              Parent BU
              <select
                value={parentBuId}
                onChange={(e) => setParentBuId(e.target.value)}
                className="mt-1 w-full rounded border px-3 py-2 dark:bg-slate-800"
              >
                <option value="">None (top level)</option>
                {flat
                  .filter(({ node }) => node.bu_id !== editBu?.bu_id)
                  .map(({ node }) => (
                    <option key={node.bu_id} value={node.bu_id}>
                      {node.name}
                    </option>
                  ))}
              </select>
            </label>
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
