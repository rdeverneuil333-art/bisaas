"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";
import { useRouter } from "next/navigation";
import { DataTable } from "@/components/tables/DataTable";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Modal } from "@/components/ui/Modal";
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
  const [userToDeactivate, setUserToDeactivate] = useState<{ user_id: string; email: string } | null>(null);
  const [deactivating, setDeactivating] = useState(false);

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

  const deactivateUser = async () => {
    if (!userToDeactivate) return;
    setDeactivating(true);
    try {
      await apiClient.delete(`/admin/users/${userToDeactivate.user_id}`);
      void qc.invalidateQueries({ queryKey: ["admin-users"] });
    } finally {
      setDeactivating(false);
      setUserToDeactivate(null);
    }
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
                    setUserToDeactivate({ user_id: String(r.user_id), email: String(r.email) });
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
      <ConfirmDialog
        open={userToDeactivate !== null}
        title="Deactivate user"
        description={
          userToDeactivate
            ? `Deactivate ${userToDeactivate.email}? They will lose access immediately.`
            : "This user will lose access immediately."
        }
        confirmLabel="Deactivate"
        loading={deactivating}
        onConfirm={() => void deactivateUser()}
        onCancel={() => setUserToDeactivate(null)}
      />

      <Modal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Invite User"
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setInviteOpen(false)}>
              Cancel
            </Button>
            <Button onClick={() => void invite()}>Send Invite</Button>
          </>
        }
      >
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="Email"
          className="input-field"
          aria-label="Invite email"
        />
        <select
          value={inviteRole}
          onChange={(e) => setInviteRole(e.target.value)}
          className="input-field mt-3"
          aria-label="Role"
        >
          <option value="admin">Admin</option>
          <option value="supervisor">Supervisor</option>
          <option value="analyst">Analyst</option>
          <option value="viewer">Viewer</option>
        </select>
      </Modal>

      <Modal
        open={editUser !== null}
        onClose={() => setEditUser(null)}
        title={editUser ? `Edit User — ${editUser.email}` : "Edit User"}
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditUser(null)}>
              Cancel
            </Button>
            <Button onClick={() => void saveEditUser()}>Save</Button>
          </>
        }
      >
        {editUser ? (
          <div className="space-y-3">
            <div>
              <label className="text-sm font-medium text-slate-700 dark:text-slate-300">Role</label>
              <select
                value={editUser.role}
                onChange={(e) => setEditUser({ ...editUser, role: e.target.value })}
                className="input-field mt-1.5"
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
              <label className="text-sm font-medium text-slate-700 dark:text-slate-300">Agent ID</label>
              <input
                value={editUser.agent_id}
                onChange={(e) => setEditUser({ ...editUser, agent_id: e.target.value })}
                placeholder="Connector agent external ID"
                className="input-field mt-1.5"
                aria-label="Agent ID"
              />
            </div>
          </div>
        ) : null}
      </Modal>

      <Modal
        open={buModalUser !== null}
        onClose={() => setBuModalUser(null)}
        title={buModalUser ? `Business Units — ${buModalUser.email}` : "Business Units"}
        description="Leave all unchecked for unrestricted access."
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setBuModalUser(null)}>
              Cancel
            </Button>
            <Button onClick={() => void saveBuAssignment()}>Save</Button>
          </>
        }
      >
        <div className="flex justify-end">
          <CheckboxListActions
            totalCount={allBUs.length}
            selectedCount={selectedBuIds.length}
            onSelectAll={() => setSelectedBuIds(allBUs.map((bu) => bu.bu_id))}
            onUnselectAll={() => setSelectedBuIds([])}
          />
        </div>
        <div className="mt-2 max-h-64 space-y-2 overflow-y-auto">
          {allBUs.map((bu) => (
            <label key={bu.bu_id} className="choice-field">
              <input
                type="checkbox"
                className="checkbox-field"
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
      </Modal>
    </div>
  );
}
