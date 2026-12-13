"use client";

import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";
import { CheckCircle2, Eye, EyeOff, Mail, Pencil, Plus, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { ConfirmDialog, Drawer } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  FieldLabel,
  Input,
  Select,
  StatusBanner,
  StatusPill,
} from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { mailApi } from "@/lib/outreach-api";
import type { EmailAccount } from "@/lib/outreach-types";

export function GmailAccountsCard() {
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);

  const [email, setEmail] = useState("");
  const [appPassword, setAppPassword] = useState("");
  const [showSecret, setShowSecret] = useState(false);
  const [displayName, setDisplayName] = useState("");
  const [syncWindowDays, setSyncWindowDays] = useState(90);
  const [dailySendLimit, setDailySendLimit] = useState(50);
  const [submitting, setSubmitting] = useState(false);

  const [busyId, setBusyId] = useState<number | null>(null);
  const [bulkBusy, setBulkBusy] = useState<"test" | "sync" | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<EmailAccount | null>(null);
  const syncPollRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [editTarget, setEditTarget] = useState<EmailAccount | null>(null);
  const [editDisplayName, setEditDisplayName] = useState("");
  const [editAppPassword, setEditAppPassword] = useState("");
  const [showEditSecret, setShowEditSecret] = useState(false);
  const [editImapHost, setEditImapHost] = useState("imap.gmail.com");
  const [editImapPort, setEditImapPort] = useState(993);
  const [editSmtpHost, setEditSmtpHost] = useState("smtp.gmail.com");
  const [editSmtpPort, setEditSmtpPort] = useState(465);
  const [editUseTls, setEditUseTls] = useState(true);
  const [editSyncWindowDays, setEditSyncWindowDays] = useState(90);
  const [editDailySendLimit, setEditDailySendLimit] = useState(50);
  const [editSaving, setEditSaving] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);

  const hintEmailId = useId();
  const hintPassId = useId();
  const editPassHintId = useId();

  useEffect(() => {
    return () => {
      if (syncPollRef.current) clearTimeout(syncPollRef.current);
    };
  }, []);

  const loadAccounts = useCallback(async () => {
    setLoading(true);
    try {
      setAccounts(await mailApi.listAccounts());
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to load email accounts.",
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  async function handleConnect(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setBanner(null);
    try {
      const res = await mailApi.connectAccount({
        email_address: email.trim(),
        app_password: appPassword,
        display_name: displayName.trim() || null,
        sync_window_days: syncWindowDays,
        daily_send_limit: dailySendLimit,
        verify_connection: true,
      });
      setEmail("");
      setAppPassword("");
      setDisplayName("");
      setBanner({
        tone: "ok",
        text: `Connected ${res.account.email_address} via IMAP & SMTP (${res.discovered_folders.length} folders ready). Background inbox sync started.`,
      });
      await loadAccounts();
      syncPollRef.current = setTimeout(() => {
        void loadAccounts();
      }, 4500);
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to connect Gmail account.",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleTest(acct: EmailAccount) {
    setBusyId(acct.id);
    setBanner(null);
    try {
      const res = await mailApi.testAccount(acct.id);
      setBanner({
        tone: res.ok ? "ok" : "danger",
        text: res.ok
          ? `${acct.email_address}: IMAP & SMTP handshake verified.`
          : res.error || "Connection test failed.",
      });
      await loadAccounts();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Connection test error.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function handleSyncNow(acct: EmailAccount) {
    setBusyId(acct.id);
    setBanner(null);
    try {
      const res = await mailApi.syncAccount(acct.id);
      const synced = Number(res.synced ?? 0);
      setBanner({
        tone: "ok",
        text: `Synced ${acct.email_address}: ${synced} new messages ingested for thread & referral intelligence.`,
      });
      await loadAccounts();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to sync inbox.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function handleTestAll() {
    setBulkBusy("test");
    setBanner(null);
    try {
      const res = await mailApi.testAllAccounts();
      const failed = res.results.filter((r) => !r.ok);
      setBanner({
        tone: failed.length === 0 ? "ok" : "danger",
        text:
          failed.length === 0
            ? `Verified IMAP & SMTP connections for all ${res.ok_count}/${res.total} Gmail accounts.`
            : `${res.ok_count}/${res.total} verified; failed: ${failed.map((f) => f.email_address).join(", ")}.`,
      });
      await loadAccounts();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to verify all accounts.",
      });
    } finally {
      setBulkBusy(null);
    }
  }

  async function handleSyncAll() {
    setBulkBusy("sync");
    setBanner(null);
    try {
      const res = await mailApi.syncAllAccounts();
      setBanner({
        tone: "ok",
        text: `Queued background IMAP sync for ${res.active_accounts} active Gmail account(s). Updating sync timestamps…`,
      });
      await loadAccounts();
      if (syncPollRef.current) clearTimeout(syncPollRef.current);
      syncPollRef.current = setTimeout(() => {
        void loadAccounts();
      }, 5000);
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to enqueue sync across accounts.",
      });
    } finally {
      setBulkBusy(null);
    }
  }

  async function handleTogglePause(acct: EmailAccount) {
    setBusyId(acct.id);
    setBanner(null);
    try {
      if (acct.status === "auth_error") {
        const res = await mailApi.testAccount(acct.id);
        setBanner({
          tone: res.ok ? "ok" : "danger",
          text: res.ok
            ? `Verified ${acct.email_address}. Account is active again.`
            : `Gmail still rejected ${acct.email_address}. Generate a new app password while signed into that mailbox, then Edit and save it.`,
        });
        await loadAccounts();
        return;
      }
      const nextStatus = acct.status === "active" ? "paused" : "active";
      await mailApi.patchAccount(acct.id, { status: nextStatus });
      await loadAccounts();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to update account status.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function handleDeleteConfirmed() {
    if (!deleteTarget) return;
    setBusyId(deleteTarget.id);
    try {
      await mailApi.deleteAccount(deleteTarget.id);
      setDeleteTarget(null);
      setBanner({ tone: "info", text: "Email account disconnected." });
      await loadAccounts();
    } finally {
      setBusyId(null);
    }
  }

  function openEdit(acct: EmailAccount) {
    setEditTarget(acct);
    setEditDisplayName(acct.display_name || "");
    setEditAppPassword("");
    setShowEditSecret(false);
    setEditImapHost(acct.imap_host || "imap.gmail.com");
    setEditImapPort(acct.imap_port || 993);
    setEditSmtpHost(acct.smtp_host || "smtp.gmail.com");
    setEditSmtpPort(acct.smtp_port || 465);
    setEditUseTls(acct.use_tls);
    setEditSyncWindowDays(acct.sync_window_days);
    setEditDailySendLimit(acct.daily_send_limit);
    setEditError(null);
  }

  function closeEdit() {
    if (editSaving) return;
    setEditTarget(null);
    setEditError(null);
    setEditAppPassword("");
    setShowEditSecret(false);
  }

  async function handleEditSave(e: FormEvent) {
    e.preventDefault();
    if (!editTarget) return;
    setEditSaving(true);
    setEditError(null);
    setBanner(null);
    try {
      const body: Parameters<typeof mailApi.patchAccount>[1] = {
        display_name: editDisplayName.trim() || null,
        sync_window_days: editSyncWindowDays,
        daily_send_limit: editDailySendLimit,
        imap_host: editImapHost.trim() || "imap.gmail.com",
        imap_port: editImapPort,
        smtp_host: editSmtpHost.trim() || "smtp.gmail.com",
        smtp_port: editSmtpPort,
        use_tls: editUseTls,
      };
      const trimmedPassword = editAppPassword.trim();
      if (trimmedPassword) {
        body.app_password = trimmedPassword;
      }
      const updated = await mailApi.patchAccount(editTarget.id, body);
      setEditTarget(null);
      setEditAppPassword("");
      setShowEditSecret(false);
      setBanner({
        tone: updated.status === "auth_error" ? "danger" : "ok",
        text:
          trimmedPassword && updated.status === "active"
            ? `Verified IMAP & SMTP for ${updated.email_address}. Account is active.`
            : `Updated ${updated.email_address} (IMAP/SMTP settings saved).`,
      });
      await loadAccounts();
    } catch (err) {
      setEditError(err instanceof ApiError ? err.message : "Failed to update email account.");
    } finally {
      setEditSaving(false);
    }
  }

  const activeAccounts = accounts.filter((a) => a.status === "active");
  const totalDailyPool = activeAccounts.reduce((acc, a) => acc + a.daily_send_limit, 0);

  return (
    <Card>
      <CardHeader
        title="Connected Gmail Accounts (App Password IMAP / SMTP)"
        description="Per-user encrypted Gmail integration for bounded 90-day inbox sync and multi-Gmail load-balanced delivery."
        action={
          <div className="flex flex-wrap items-center gap-2">
            {accounts.length > 0 && (
              <>
                <span className="text-xs font-mono text-[var(--ink-secondary)] px-2.5 py-1 rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] tabular-nums">
                  {activeAccounts.length} active • {totalDailyPool}/day pool
                </span>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={bulkBusy !== null}
                  onClick={() => void handleTestAll()}
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  {bulkBusy === "test" ? "Testing…" : "Test All"}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="primary"
                  disabled={bulkBusy !== null || activeAccounts.length === 0}
                  onClick={() => void handleSyncAll()}
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  {bulkBusy === "sync" ? "Queueing…" : `Sync All (${activeAccounts.length})`}
                </Button>
              </>
            )}
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--signal)]">
              <ShieldCheck className="w-4 h-4" />
              Fernet-encrypted at rest
            </span>
          </div>
        }
      />

      <div className="p-6 space-y-6">
        {banner && <StatusBanner tone={banner.tone}>{banner.text}</StatusBanner>}

        {loading ? (
          <p className="text-xs text-[var(--ink-muted)]">Loading connected accounts…</p>
        ) : accounts.length === 0 ? (
          <EmptyState
            title="No Gmail accounts connected"
            description="Add a Google App Password (with 2-Step Verification enabled on your Google Account) below."
          />
        ) : (
          <div className="space-y-3">
            {accounts.map((acct) => (
              <div
                key={acct.id}
                className="flex flex-col md:flex-row md:items-center justify-between gap-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)]/40 p-4"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2 min-w-0">
                    <Mail className="w-4 h-4 text-[var(--signal)] shrink-0" />
                    <span className="font-medium text-sm text-[var(--ink)] truncate min-w-0">
                      {acct.email_address}
                    </span>
                    {acct.display_name && (
                      <span className="text-xs text-[var(--ink-secondary)] shrink-0 hidden sm:inline">
                        ({acct.display_name})
                      </span>
                    )}
                    <StatusPill status={acct.status} />
                  </div>
                  <div className="text-xs text-[var(--ink-muted)] flex flex-wrap gap-x-4 gap-y-1 tabular-nums">
                    <span>
                      Window:{" "}
                      {acct.sync_window_days === 0 ? "All history" : `${acct.sync_window_days}d`}
                    </span>
                    <span>Daily cap: {acct.daily_send_limit}/day</span>
                    <span>
                      Last sync: {acct.last_sync_at ? formatIST(acct.last_sync_at) : "Never"}
                    </span>
                  </div>
                  {acct.last_error && (
                    <p className="text-xs text-[var(--status-danger)]">{acct.last_error}</p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={busyId === acct.id}
                    onClick={() => openEdit(acct)}
                    aria-label={`Edit ${acct.email_address}`}
                  >
                    <Pencil className="w-3.5 h-3.5" />
                    Edit
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={busyId === acct.id}
                    onClick={() => handleTest(acct)}
                  >
                    Test
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    disabled={busyId === acct.id}
                    onClick={() => handleSyncNow(acct)}
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    Sync now
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={busyId === acct.id}
                    onClick={() => handleTogglePause(acct)}
                  >
                    {acct.status === "active" ? "Pause" : acct.status === "auth_error" ? "Retest" : "Resume"}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="danger"
                    disabled={busyId === acct.id}
                    onClick={() => setDeleteTarget(acct)}
                    aria-label={`Disconnect ${acct.email_address}`}
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}

        <form
          onSubmit={handleConnect}
          className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] p-4 space-y-4"
        >
          <div className="text-sm font-semibold text-[var(--ink)] flex items-center gap-1.5">
            <Plus className="w-4 h-4 text-[var(--signal)]" />
            Connect Gmail Account
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="mwg-field">
              <FieldLabel htmlFor="gmail-addr">Gmail address</FieldLabel>
              <span id={hintEmailId} className="block text-xs text-[var(--ink-muted)] mb-1">
                Format: yourname@gmail.com
              </span>
              <Input
                id="gmail-addr"
                name="email_address"
                type="email"
                required
                autoComplete="email"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                aria-describedby={hintEmailId}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="yourname@gmail.com"
              />
            </div>

            <div className="mwg-field">
              <FieldLabel htmlFor="gmail-app-pass">16-character Google App Password</FieldLabel>
              <span id={hintPassId} className="block text-xs text-[var(--ink-muted)] mb-1">
                Generated in Google Account → Security → App passwords (encrypted, never shown again)
              </span>
              <div className="relative flex items-center">
                <Input
                  id="gmail-app-pass"
                  name="app_password"
                  type={showSecret ? "text" : "password"}
                  required
                  minLength={6}
                  autoComplete="new-password"
                  autoCorrect="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  aria-describedby={hintPassId}
                  value={appPassword}
                  onChange={(e) => setAppPassword(e.target.value)}
                  placeholder="abcd efgh ijkl mnop"
                  className="pr-10 font-mono text-xs"
                />
                <button
                  type="button"
                  aria-pressed={showSecret}
                  aria-label={showSecret ? "Hide app password" : "Show app password"}
                  onClick={() => setShowSecret((v) => !v)}
                  className="absolute right-2 p-1 rounded text-[var(--ink-muted)] hover:text-[var(--ink)]"
                >
                  {showSecret ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div>
              <FieldLabel htmlFor="gmail-display-name">Sender display name</FieldLabel>
              <Input
                id="gmail-display-name"
                name="display_name"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="e.g. Koushik"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-start">
              <div>
                <FieldLabel htmlFor="gmail-sync-window" className="whitespace-nowrap">Initial sync window</FieldLabel>
                <Select
                  id="gmail-sync-window"
                  value={syncWindowDays}
                  onChange={(e) => setSyncWindowDays(Number(e.target.value))}
                >
                  <option value={30}>Last 30 days</option>
                  <option value={90}>Last 90 days (Recommended)</option>
                  <option value={365}>Last 1 year</option>
                  <option value={0}>All history</option>
                </Select>
              </div>
              <div>
                <FieldLabel htmlFor="gmail-daily-cap">Daily limit</FieldLabel>
                <Input
                  id="gmail-daily-cap"
                  type="number"
                  min={1}
                  max={200}
                  value={dailySendLimit}
                  onChange={(e) => setDailySendLimit(Number(e.target.value))}
                  className="tabular-nums"
                />
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between flex-wrap gap-3">
            <p className="text-xs text-[var(--ink-muted)]">
              Connects to <code className="font-mono">imap.gmail.com:993</code> &{" "}
              <code className="font-mono">smtp.gmail.com:465</code> and verifies credentials before saving.
            </p>
            <Button type="submit" variant="primary" disabled={submitting}>
              {submitting ? "Verifying & connecting…" : "Verify & Connect Gmail"}
            </Button>
          </div>
        </form>
      </div>

      <ConfirmDialog
        open={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDeleteConfirmed}
        title={`Disconnect ${deleteTarget?.email_address || "account"}?`}
        description="Removes stored encrypted credentials and stops future IMAP sync or sending from this Gmail account."
        confirmLabel="Disconnect"
        tone="danger"
        busy={busyId !== null}
      />

      <Drawer
        open={editTarget !== null}
        onClose={closeEdit}
        title="Edit Gmail account"
        description={editTarget?.email_address}
        maxWidth="max-w-lg"
      >
        {editTarget && (
          <form onSubmit={handleEditSave} className="p-5 space-y-4">
            <div>
              <FieldLabel htmlFor="edit-gmail-addr">Gmail address</FieldLabel>
              <Input
                id="edit-gmail-addr"
                value={editTarget.email_address}
                readOnly
                disabled
                className="opacity-80"
              />
            </div>

            <div>
              <FieldLabel htmlFor="edit-gmail-display-name">Sender display name</FieldLabel>
              <Input
                id="edit-gmail-display-name"
                name="display_name"
                value={editDisplayName}
                onChange={(e) => setEditDisplayName(e.target.value)}
                placeholder="e.g. Koushik"
              />
            </div>

            <div className="mwg-field">
              <FieldLabel htmlFor="edit-gmail-app-pass">App password</FieldLabel>
              <span id={editPassHintId} className="block text-xs text-[var(--ink-muted)] mb-1">
                Leave blank to keep existing app password
              </span>
              <div className="relative flex items-center">
                <Input
                  id="edit-gmail-app-pass"
                  name="app_password"
                  type={showEditSecret ? "text" : "password"}
                  minLength={6}
                  autoComplete="new-password"
                  autoCorrect="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  aria-describedby={editPassHintId}
                  value={editAppPassword}
                  onChange={(e) => setEditAppPassword(e.target.value)}
                  placeholder="Leave blank to keep existing"
                  className="pr-10 font-mono text-xs"
                />
                <button
                  type="button"
                  aria-pressed={showEditSecret}
                  aria-label={showEditSecret ? "Hide app password" : "Show app password"}
                  onClick={() => setShowEditSecret((v) => !v)}
                  className="absolute right-2 p-1 rounded text-[var(--ink-muted)] hover:text-[var(--ink)]"
                >
                  {showEditSecret ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-[1fr_7rem] gap-3">
              <div>
                <FieldLabel htmlFor="edit-imap-host">IMAP host</FieldLabel>
                <Input
                  id="edit-imap-host"
                  value={editImapHost}
                  onChange={(e) => setEditImapHost(e.target.value)}
                  placeholder="imap.gmail.com"
                  className="font-mono text-xs"
                />
              </div>
              <div>
                <FieldLabel htmlFor="edit-imap-port">IMAP port</FieldLabel>
                <Input
                  id="edit-imap-port"
                  type="number"
                  min={1}
                  max={65535}
                  value={editImapPort}
                  onChange={(e) => setEditImapPort(Number(e.target.value))}
                  className="tabular-nums"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-[1fr_7rem] gap-3">
              <div>
                <FieldLabel htmlFor="edit-smtp-host">SMTP host</FieldLabel>
                <Input
                  id="edit-smtp-host"
                  value={editSmtpHost}
                  onChange={(e) => setEditSmtpHost(e.target.value)}
                  placeholder="smtp.gmail.com"
                  className="font-mono text-xs"
                />
              </div>
              <div>
                <FieldLabel htmlFor="edit-smtp-port">SMTP port</FieldLabel>
                <Input
                  id="edit-smtp-port"
                  type="number"
                  min={1}
                  max={65535}
                  value={editSmtpPort}
                  onChange={(e) => setEditSmtpPort(Number(e.target.value))}
                  className="tabular-nums"
                />
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink)] cursor-pointer">
              <input
                type="checkbox"
                checked={editUseTls}
                onChange={(e) => setEditUseTls(e.target.checked)}
                className="accent-[var(--signal)]"
              />
              Use TLS
            </label>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <FieldLabel htmlFor="edit-gmail-sync-window">Sync window</FieldLabel>
                <Select
                  id="edit-gmail-sync-window"
                  value={editSyncWindowDays}
                  onChange={(e) => setEditSyncWindowDays(Number(e.target.value))}
                >
                  <option value={30}>Last 30 days</option>
                  <option value={90}>Last 90 days (Recommended)</option>
                  <option value={365}>Last 1 year</option>
                  <option value={0}>All history</option>
                </Select>
              </div>
              <div>
                <FieldLabel htmlFor="edit-gmail-daily-cap">Daily limit</FieldLabel>
                <Input
                  id="edit-gmail-daily-cap"
                  type="number"
                  min={1}
                  max={200}
                  value={editDailySendLimit}
                  onChange={(e) => setEditDailySendLimit(Number(e.target.value))}
                  className="tabular-nums"
                />
              </div>
            </div>

            {editError && <StatusBanner tone="danger">{editError}</StatusBanner>}

            <div className="flex justify-end gap-2 pt-2 border-t border-[var(--border)]">
              <Button type="button" variant="secondary" size="sm" onClick={closeEdit} disabled={editSaving}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" size="sm" disabled={editSaving}>
                {editSaving ? "Saving…" : "Save changes"}
              </Button>
            </div>
          </form>
        )}
      </Drawer>
    </Card>
  );
}
