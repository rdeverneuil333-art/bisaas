"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";
import { useRouter } from "next/navigation";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { CheckboxListActions } from "@/components/ui/CheckboxListActions";

type BuNode = {
  bu_id: string;
  name: string;
  children?: BuNode[];
};

function flattenBUs(nodes: BuNode[]): BuNode[] {
  const out: BuNode[] = [];
  for (const n of nodes) {
    out.push(n);
    if (n.children?.length) out.push(...flattenBUs(n.children));
  }
  return out;
}

export default function UsersAdminPage() {
  const router = useRouter();
  const role = useAuthStore((s) => s.user?.role);
  const qc = useQueryClient();
  const [inviteOpen, setInviteOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("analyst");
  const [buModalUser, setBuModalUser] = useState<{ user_id: string; email: string; bu_ids: string[] } | null>(
    null
  );
  const [selectedBuIds, setSelectedBuIds] = useState<string[]>([]);
  const [editUser, setEditUser] = useState<{
    user_id: string;
    email: string;
    role: string;
    agent_id: string;
  } | null>(null);

  useEffect(() => {
    if (role && role !== "admin") router.replace("/dashboard");
  }, [role, router]);

  const { data: users = [], isLoading, isError, refetch } = useQuery({
    queryKey: ["admin-users"],
    queryFn: async () => {
      const { data } = await apiClient.get("/admin/users");
      return data.items ?? [];
    },
  });

  const { data: buTree = [] } = useQuery({
    queryKey: ["admin-business-units"],
    queryFn: async () => {
      const { data } = await apiClient.get("/admin/business-units");
      return (data.items ?? []) as BuNode[];
    },
  });

  const allBUs = flattenBUs(buTree);

  const invite = async () => {
    await apiClient.post("/admin/users/invite", { email, role: inviteRole });
    setInviteOpen(false);
    void qc.invalidateQueries({ queryKey: ["admin-users"] });
  };

  const openBuModal = (row: Record<string, unknown>) => {
    const buIds = Array.isArray(row.bu_ids) ? (row.bu_ids as string[]) : [];
    setBuModalUser({
      user_id: String(row.user_id),
      email: String(row.email),
      bu_ids: buIds,
    });
    setSelectedBuIds(buIds);
  };

  const saveBuAssignment = async () => {
    if (!buModalUser) return;
    await apiClient.put(`/admin/users/${buModalUser.user_id}/business-units`, {
      bu_ids: selectedBuIds,
    });
    setBuModalUser(null);
    void qc.invalidateQueries({ queryKey: ["admin-users"] });
  };

  const openEditModal = (row: Record<string, unknown>) => {
    setEditUser({
      user_id: String(row.user_id),
      email: String(row.email),
      role: String(row.role),
      agent_id: row.agent_id ? String(row.agent_id) : "",
    });
  };

  const saveEditUser = async () => {
    if (!editUser) return;
    await apiClient.put(`/admin/users/${editUser.user_id}/role`, {
      role: editUser.role,
      agent_id: editUser.agent_id.trim() || null,
    });
    setEditUser(null);
    void qc.invalidateQueries({ queryKey: ["admin-users"] });
  };

  if (isError) {
    return (
      <div className="p-6">
        <ErrorCard message="Could not load users." onRetry={() => void refetch()} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">User Management</h1>
        <button
          type="button"
          onClick={() => setInviteOpen(true)}
          className="rounded-lg bg-brand-600 px-4 py-2 text-white"
          aria-label="Invite user"
        >
          Invite User
        </button>
      </div>
      <DataTable
        columns={[
          { key: "full_name", label: "Name", sortable: true },
          { key: "email", label: "Email", sortable: true },
          {
            key: "role",
            label: "Role",
            render: (r) => (
              <select
                value={String(r.role)}
                className="rounded border px-2 py-0.5 text-xs dark:bg-slate-800"
                aria-label={`Role for ${String(r.email)}`}
                onClick={(e) => e.stopPropagation()}
                onChange={(e) => {
                  void apiClient
                    .put(`/admin/users/${r.user_id}/role`, {
                      role: e.target.value,
                      agent_id: r.agent_id ?? null,
                    })
                    .then(() => {
                      void qc.invalidateQueries({ queryKey: ["admin-users"] });
                    });
                }}
              >
                <option value="admin">Admin</option>
                <option value="supervisor">Supervisor</option>
                <option value="analyst">Analyst</option>
                <option value="agent">Agent</option>
                <option value="viewer">Viewer</option>
              </select>
            ),
          },
          {
            key: "agent_id",
            label: "Agent ID",
            render: (r) => (r.agent_id ? String(r.agent_id) : "--"),
          },
          {
            key: "bu_ids",
            label: "Business Units",
            render: (r) => {
              const ids = (r.bu_ids as string[]) ?? [];
              return (
                <button
                  type="button"
                  className="text-left text-sm text-brand-600 hover:underline"
                  onClick={(e) => {
                    e.stopPropagation();
                    openBuModal(r);
                  }}
                >
                  {ids.length === 0 ? "All (unrestricted)" : `${ids.length} assigned`}
                </button>
              );
            },
          },
          { key: "last_login", label: "Last Login", sortable: true },
          {
            key: "actions",
            label: "Actions",
            render: (r) => (
              <button
                type="button"
                className="text-sm text-brand-600 hover:underline"
                onClick={(e) => {
                  e.stopPropagation();
                  openEditModal(r);
                }}
              >
                Edit
              </button>
            ),
          },
          {
            key: "is_active",
            label: "Status",
            render: (r) =>
              r.is_active ? (
                <button
                  type="button"
                  className="text-xs text-critical hover:underline"
                  onClick={(e) => {
                    e.stopPropagation();
                    if (!confirm(`Deactivate ${String(r.email)}?`)) return;
                    void apiClient.delete(`/admin/users/${r.user_id}`).then(() => {
                      void qc.invalidateQueries({ queryKey: ["admin-users"] });
                    });
                  }}
                >
                  Deactivate
                </button>
              ) : (
                "Inactive"
              ),
          },
        ]}
        data={users as Record<string, unknown>[]}
        loading={isLoading}
        pagination
      />
      {inviteOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="w-full max-w-sm rounded-xl bg-white p-6 dark:bg-slate-900" role="dialog">
            <h2 className="font-semibold">Invite User</h2>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Email"
              className="mt-3 w-full rounded border px-3 py-2 dark:bg-slate-800"
              aria-label="Invite email"
            />
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value)}
              className="mt-2 w-full rounded border px-3 py-2 dark:bg-slate-800"
              aria-label="Role"
            >
              <option value="admin">Admin</option>
              <option value="supervisor">Supervisor</option>
              <option value="analyst">Analyst</option>
              <option value="viewer">Viewer</option>
            </select>
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" onClick={() => setInviteOpen(false)} className="rounded border px-4 py-2 text-sm">
                Cancel
              </button>
              <button type="button" onClick={() => void invite()} className="rounded bg-brand-600 px-4 py-2 text-sm text-white">
                Send Invite
              </button>
            </div>
          </div>
        </div>
      )}
      {editUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 dark:bg-slate-900" role="dialog">
            <h2 className="font-semibold">Edit User — {editUser.email}</h2>
            <div className="mt-4 space-y-3">
              <div>
                <label className="text-sm font-medium">Role</label>
                <select
                  value={editUser.role}
                  onChange={(e) => setEditUser({ ...editUser, role: e.target.value })}
                  className="mt-1 w-full rounded border px-3 py-2 text-sm dark:bg-slate-800"
                  aria-label="User role"
                >
                  <option value="admin">Admin</option>
                  <option value="supervisor">Supervisor</option>
                  <option value="analyst">Analyst</option>
                  <option value="agent">Agent</option>
                  <option value="viewer">Viewer</option>
                </select>
              </div>
              <div>
                <label className="text-sm font-medium">Agent ID</label>
                <input
                  value={editUser.agent_id}
                  onChange={(e) => setEditUser({ ...editUser, agent_id: e.target.value })}
                  placeholder="Connector agent external ID"
                  className="mt-1 w-full rounded border px-3 py-2 text-sm dark:bg-slate-800"
                  aria-label="Agent ID"
                />
              </div>
            </div>
            <div className="mt-6 flex justify-end gap-2">
              <button type="button" onClick={() => setEditUser(null)} className="rounded border px-4 py-2 text-sm">
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void saveEditUser()}
                className="rounded bg-brand-600 px-4 py-2 text-sm text-white"
              >
                Save
              </button>
            </div>
          </div>
        </div>
      )}
      {buModalUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 dark:bg-slate-900" role="dialog">
            <h2 className="font-semibold">Business Units — {buModalUser.email}</h2>
            <p className="mt-1 text-xs text-slate-500">Leave all unchecked for unrestricted access.</p>
            <div className="mt-3 flex justify-end">
              <CheckboxListActions
                totalCount={allBUs.length}
                selectedCount={selectedBuIds.length}
                onSelectAll={() => setSelectedBuIds(allBUs.map((bu) => bu.bu_id))}
                onUnselectAll={() => setSelectedBuIds([])}
              />
            </div>
            <div className="mt-2 max-h-64 space-y-2 overflow-y-auto">
              {allBUs.map((bu) => (
                <label key={bu.bu_id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={selectedBuIds.includes(bu.bu_id)}
                    onChange={(e) => {
                      setSelectedBuIds((prev) =>
                        e.target.checked ? [...prev, bu.bu_id] : prev.filter((id) => id !== bu.bu_id)
                      );
                    }}
                  />
                  {bu.name}
                </label>
              ))}
            </div>
            <div className="mt-6 flex justify-end gap-2">
              <button type="button" onClick={() => setBuModalUser(null)} className="rounded border px-4 py-2 text-sm">
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void saveBuAssignment()}
                className="rounded bg-brand-600 px-4 py-2 text-sm text-white"
              >
                Save
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
