"use client";

import { useEffect, useState } from "react";
import { RefreshCw, Shield, ShieldOff, UserCheck, UserX } from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import {
  Button,
  Card,
  EmptyState,
  StatusBanner,
  StatusPill,
  TableSkeleton,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuthOrFetch } from "@/lib/auth";
import { formatIST } from "@/lib/format";
import type { User } from "@/lib/types";

export default function UsersPage() {
  const { user: currentUser, isAdmin, loading: authLoading } = useAuthOrFetch();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  async function loadUsers() {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<User[]>("/api/v1/users");
      setUsers(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load users.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (authLoading) return;
    if (!isAdmin) {
      setLoading(false);
      return;
    }
    void loadUsers();
  }, [authLoading, isAdmin]);

  async function handleUpdateUser(target: User, patch: { role?: "admin" | "user"; is_active?: boolean }) {
    setBusyId(target.id);
    try {
      const updated = await apiFetch<User>(`/api/v1/users/${target.id}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      toast.success(`Updated ${updated.username}.`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Failed to update user.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <AppShell
      title="Users"
      subtitle="Manage registered user accounts, roles, and access"
      actions={
        isAdmin ? (
          <Button variant="secondary" size="sm" onClick={loadUsers} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        ) : undefined
      }
    >
      {!authLoading && !isAdmin ? (
        <StatusBanner tone="danger">
          Administrator access is required to manage user accounts.
        </StatusBanner>
      ) : (
        <>
          {error && (
            <StatusBanner tone="danger" className="mb-5">
              {error}
            </StatusBanner>
          )}

          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="bg-[var(--surface-subtle)] border-b border-[var(--border)] text-xs tracking-wide text-[var(--ink-muted)]">
                  <tr>
                    <th scope="col" className="px-4 py-3 font-semibold">User</th>
                    <th scope="col" className="px-4 py-3 font-semibold">Email</th>
                    <th scope="col" className="px-4 py-3 font-semibold">Role</th>
                    <th scope="col" className="px-4 py-3 font-semibold">Status</th>
                    <th scope="col" className="px-4 py-3 font-semibold">Last login (IST)</th>
                    <th scope="col" className="px-4 py-3 font-semibold text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {loading ? (
                    <TableSkeleton rows={4} cols={6} />
                  ) : users.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="p-8">
                        <EmptyState title="No users found" description="Registered accounts will appear here." />
                      </td>
                    </tr>
                  ) : (
                    users.map((u) => {
                      const isSelf = currentUser?.id === u.id;
                      const isBusy = busyId === u.id;
                      return (
                        <tr key={u.id} className="hover:bg-[var(--surface-subtle)]/60">
                          <td className="px-4 py-3.5">
                            <div className="flex items-center gap-2 font-medium text-[var(--ink)]">
                              <span>{u.full_name || u.username}</span>
                              {isSelf && (
                                <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-[var(--signal-soft)] border border-[var(--signal-border)] text-[var(--signal-hover)] text-[11px] font-medium">
                                  (you)
                                </span>
                              )}
                            </div>
                            <div className="text-xs text-[var(--ink-muted)] font-mono">
                              @{u.username}
                            </div>
                          </td>
                          <td className="px-4 py-3.5 text-xs text-[var(--ink-secondary)]">
                            {u.email || "—"}
                          </td>
                          <td className="px-4 py-3.5">
                            <span
                              className={`inline-flex items-center px-2.5 py-0.5 rounded-full border text-xs font-medium capitalize ${
                                u.role === "admin"
                                  ? "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border-[var(--status-ok-border)]"
                                  : "bg-[var(--surface-subtle)] text-[var(--ink-secondary)] border-[var(--border)]"
                              }`}
                            >
                              {u.role}
                            </span>
                          </td>
                          <td className="px-4 py-3.5">
                            <StatusPill status={u.is_active ? "active" : "paused"} />
                          </td>
                          <td className="px-4 py-3.5 font-mono text-xs text-[var(--ink-muted)] tabular-nums whitespace-nowrap">
                            {formatIST(u.last_login_at)}
                          </td>
                          <td className="px-4 py-3.5 text-right">
                            <div className="inline-flex items-center gap-1.5">
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                disabled={isBusy}
                                onClick={() =>
                                  handleUpdateUser(u, {
                                    role: u.role === "admin" ? "user" : "admin",
                                  })
                                }
                              >
                                {u.role === "admin" ? (
                                  <>
                                    <ShieldOff className="w-3.5 h-3.5" />
                                    Make user
                                  </>
                                ) : (
                                  <>
                                    <Shield className="w-3.5 h-3.5" />
                                    Make admin
                                  </>
                                )}
                              </Button>
                              <Button
                                type="button"
                                variant={u.is_active ? "danger" : "secondary"}
                                size="sm"
                                disabled={isBusy || isSelf}
                                className={
                                  !u.is_active
                                    ? "bg-[var(--signal-soft)] text-[var(--signal-hover)] border-[var(--signal-border)] hover:bg-[var(--signal-soft)]/80"
                                    : undefined
                                }
                                onClick={() =>
                                  handleUpdateUser(u, { is_active: !u.is_active })
                                }
                              >
                                {u.is_active ? (
                                  <>
                                    <UserX className="w-3.5 h-3.5" />
                                    Disable
                                  </>
                                ) : (
                                  <>
                                    <UserCheck className="w-3.5 h-3.5" />
                                    Enable
                                  </>
                                )}
                              </Button>
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </AppShell>
  );
}
