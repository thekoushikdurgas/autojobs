"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Download, RefreshCw, RotateCcw, Send } from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import {
  IndeterminateCheckbox,
  SelectionActionBar,
  SortableTh,
} from "@/components/ui/DataTable";
import { ErrorDetailButton } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  Select,
  Skeleton,
  StatusBanner,
  StatusPill,
  TableSkeleton,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import {
  computeSelectionState,
  downloadCsv,
  toggleAllVisibleSelection,
  toggleRowSelection,
  toggleSort,
  type SortState,
} from "@/lib/table";
import type {
  NotificationLog,
  NotificationOutbox,
  TelegramCommandInfo,
  TelegramCommandLog,
} from "@/lib/types";

type OutboxSortKey = "job" | "status" | "attempt_count" | "last_error" | "created_at";
type LogSortKey = "sent_at" | "status" | "http_status" | "external_message_id" | "error_message";

export default function NotificationsPage() {
  const [logs, setLogs] = useState<NotificationLog[]>([]);
  const [outbox, setOutbox] = useState<NotificationOutbox[]>([]);
  const [commands, setCommands] = useState<TelegramCommandInfo[]>([]);
  const [commandsEnabled, setCommandsEnabled] = useState<boolean>(true);
  const [cmdHistory, setCmdHistory] = useState<TelegramCommandLog[]>([]);
  const [cmdStatus, setCmdStatus] = useState("");
  const [outboxStatus, setOutboxStatus] = useState("");
  const [logStatus, setLogStatus] = useState("");
  const [cfg, setCfg] = useState<{
    telegram_token_configured: boolean;
    telegram_chat_id_configured: boolean;
  } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loadingOutbox, setLoadingOutbox] = useState(true);
  const [loadingLogs, setLoadingLogs] = useState(true);
  const [loadingCmdHistory, setLoadingCmdHistory] = useState(true);
  const [bulkBusy, setBulkBusy] = useState(false);

  const [outboxSort, setOutboxSort] = useState<SortState<OutboxSortKey> | null>({
    key: "created_at",
    direction: "desc",
  });
  const [logSort, setLogSort] = useState<SortState<LogSortKey> | null>({
    key: "sent_at",
    direction: "desc",
  });
  const [selectedOutboxIds, setSelectedOutboxIds] = useState<Set<number>>(new Set());
  const [selectedLogIds, setSelectedLogIds] = useState<Set<number>>(new Set());

  const loadOutbox = useCallback(async () => {
    setLoadingOutbox(true);
    try {
      const sp = new URLSearchParams();
      if (outboxStatus) sp.set("status", outboxStatus);
      sp.set("sort_by", outboxSort?.key ?? "created_at");
      sp.set("sort_dir", outboxSort?.direction ?? "desc");
      const o = await apiFetch<NotificationOutbox[]>(`/api/v1/notifications/outbox?${sp.toString()}`);
      setOutbox(o);
      setSelectedOutboxIds(new Set());
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to load notification outbox.");
    } finally {
      setLoadingOutbox(false);
    }
  }, [outboxStatus, outboxSort]);

  const loadLogs = useCallback(async () => {
    setLoadingLogs(true);
    try {
      const sp = new URLSearchParams();
      if (logStatus) sp.set("status", logStatus);
      sp.set("sort_by", logSort?.key ?? "sent_at");
      sp.set("sort_dir", logSort?.direction ?? "desc");
      const l = await apiFetch<NotificationLog[]>(`/api/v1/notifications/logs?${sp.toString()}`);
      setLogs(l);
      setSelectedLogIds(new Set());
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to load delivery audit logs.");
    } finally {
      setLoadingLogs(false);
    }
  }, [logStatus, logSort]);

  const loadCmdHistory = useCallback(async () => {
    setLoadingCmdHistory(true);
    try {
      const sp = new URLSearchParams();
      if (cmdStatus) sp.set("status", cmdStatus);
      const rows = await apiFetch<TelegramCommandLog[]>(
        `/api/v1/notifications/command-history?${sp.toString()}`
      );
      setCmdHistory(rows);
    } catch {
      // Non-fatal if command history endpoint is empty or unavailable
    } finally {
      setLoadingCmdHistory(false);
    }
  }, [cmdStatus]);

  async function loadAll() {
    setErr(null);
    await Promise.all([
      loadLogs(),
      loadOutbox(),
      loadCmdHistory(),
      apiFetch<{ telegram_token_configured: boolean; telegram_chat_id_configured: boolean }>(
        "/api/v1/notifications/config-status"
      )
        .then(setCfg)
        .catch(() => { }),
      apiFetch<{ enabled: boolean; commands: TelegramCommandInfo[] }>(
        "/api/v1/notifications/commands"
      )
        .then((res) => {
          setCommandsEnabled(Boolean(res.enabled));
          setCommands(res.commands || []);
        })
        .catch(() => { }),
    ]);
  }

  useEffect(() => {
    apiFetch<{ telegram_token_configured: boolean; telegram_chat_id_configured: boolean }>(
      "/api/v1/notifications/config-status"
    )
      .then(setCfg)
      .catch(() => { });
    apiFetch<{ enabled: boolean; commands: TelegramCommandInfo[] }>(
      "/api/v1/notifications/commands"
    )
      .then((res) => {
        setCommandsEnabled(Boolean(res.enabled));
        setCommands(res.commands || []);
      })
      .catch(() => { });
  }, []);

  useEffect(() => {
    void loadOutbox();
  }, [loadOutbox]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  useEffect(() => {
    void loadCmdHistory();
  }, [loadCmdHistory]);

  const loading = loadingOutbox || loadingLogs || loadingCmdHistory;

  const outboxIds = useMemo(() => outbox.map((i) => i.id), [outbox]);
  const outboxSelection = useMemo(
    () => computeSelectionState(outboxIds, selectedOutboxIds),
    [outboxIds, selectedOutboxIds]
  );
  const selectedOutboxItems = useMemo(
    () => outbox.filter((i) => selectedOutboxIds.has(i.id)),
    [outbox, selectedOutboxIds]
  );
  const retryableSelected = useMemo(
    () => selectedOutboxItems.filter((i) => i.status !== "sent"),
    [selectedOutboxItems]
  );

  const logIds = useMemo(() => logs.map((l) => l.id), [logs]);
  const logSelection = useMemo(
    () => computeSelectionState(logIds, selectedLogIds),
    [logIds, selectedLogIds]
  );
  const selectedLogItems = useMemo(
    () => logs.filter((l) => selectedLogIds.has(l.id)),
    [logs, selectedLogIds]
  );

  async function handleTest() {
    setErr(null);
    try {
      await apiFetch("/api/v1/notifications/test", { method: "POST" });
      toast.success("Test Telegram alert sent successfully.");
      await loadAll();
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Failed to send test alert.");
    }
  }

  async function handleRetry(id: number) {
    setErr(null);
    try {
      await apiFetch(`/api/v1/notifications/outbox/${id}/retry`, { method: "POST" });
      toast.success(`Queued retry for outbox #${id}.`);
      await loadAll();
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : `Failed to retry outbox #${id}.`);
    }
  }

  async function handleBulkRetry() {
    if (retryableSelected.length === 0) return;
    setBulkBusy(true);
    setErr(null);
    try {
      await Promise.all(
        retryableSelected.map((item) =>
          apiFetch(`/api/v1/notifications/outbox/${item.id}/retry`, { method: "POST" })
        )
      );
      toast.success(`Queued retry for ${retryableSelected.length} selected outbox items.`);
      await loadAll();
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Bulk retry failed.");
    } finally {
      setBulkBusy(false);
    }
  }

  function handleExportOutbox() {
    downloadCsv(
      "infrahirejobs-notification-outbox.csv",
      ["Outbox ID", "Job", "Status", "Attempts", "Last Error", "Created (IST)"],
      selectedOutboxItems.map((item) => [
        item.id,
        item.job_posting_id
          ? String(item.payload_json?.title || `Job #${item.job_posting_id}`)
          : "",
        item.status,
        item.attempt_count,
        item.last_error || "",
        formatIST(item.created_at),
      ])
    );
    toast.success(`Exported ${selectedOutboxItems.length} outbox items to CSV.`);
  }

  function handleExportLogs() {
    downloadCsv(
      "infrahirejobs-notification-logs.csv",
      ["Log ID", "Sent At (IST)", "Status", "HTTP Status", "Message ID", "Error"],
      selectedLogItems.map((log) => [
        log.id,
        formatIST(log.sent_at),
        log.status,
        log.http_status ?? "",
        log.external_message_id || "",
        log.error_message || "",
      ])
    );
    toast.success(`Exported ${selectedLogItems.length} delivery logs to CSV.`);
  }

  return (
    <AppShell
      title="Telegram notifications"
      subtitle="Idempotent outbox queue and Telegram Bot API delivery history"
      actions={
        <>
          <Button variant="secondary" size="sm" onClick={() => void loadAll()} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button variant="primary" size="sm" onClick={handleTest}>
            <Send className="w-3.5 h-3.5" />
            Send test alert
          </Button>
        </>
      }
    >
      {cfg && (
        <StatusBanner
          tone={
            cfg.telegram_token_configured && cfg.telegram_chat_id_configured ? "ok" : "warn"
          }
          className="mb-5"
        >
          Telegram secret status: Bot token{" "}
          <strong>{cfg.telegram_token_configured ? "configured" : "missing"}</strong> / Chat ID{" "}
          <strong>{cfg.telegram_chat_id_configured ? "configured" : "missing"}</strong>. Configure
          credentials in{" "}
          <Link href="/settings" className="underline font-medium hover:text-[var(--signal)]">
            Settings
          </Link>{" "}
          or via server environment variables.
        </StatusBanner>
      )}

      {err && (
        <StatusBanner tone="danger" className="mb-5">
          {err}
        </StatusBanner>
      )}

      <div className="space-y-6">
        <Card className="overflow-hidden">
          <CardHeader
            title={`Notification outbox (${outbox.length})`}
            description="Pending, sent, and retryable alerts queued for Telegram"
            action={
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={handleExportOutbox}
                  disabled={outbox.length === 0}
                >
                  <Download className="w-3.5 h-3.5" />
                  Export CSV
                </Button>
                <div className="w-36">
                  <Select
                    aria-label="Filter outbox by status"
                    value={outboxStatus}
                    onChange={(e) => setOutboxStatus(e.target.value)}
                    className="py-1.5 text-xs"
                  >
                    <option value="">All statuses</option>
                    <option value="pending">Pending</option>
                    <option value="processing">Processing</option>
                    <option value="sent">Sent</option>
                    <option value="failed">Failed</option>
                    <option value="dead">Dead</option>
                  </Select>
                </div>
              </div>
            }
          />
          <SelectionActionBar
            selectedCount={selectedOutboxItems.length}
            onClear={() => setSelectedOutboxIds(new Set())}
          >
            {retryableSelected.length > 0 && (
              <Button variant="secondary" size="sm" disabled={bulkBusy} onClick={handleBulkRetry}>
                <RotateCcw className="w-3.5 h-3.5" />
                Retry ({retryableSelected.length})
              </Button>
            )}
            <Button variant="secondary" size="sm" onClick={handleExportOutbox}>
              <Download className="w-3.5 h-3.5" />
              Export CSV
            </Button>
          </SelectionActionBar>

          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-[var(--surface-subtle)] border-b border-[var(--border)] text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)]">
                <tr>
                  <th scope="col" className="px-4 py-3 w-10">
                    <IndeterminateCheckbox
                      checked={outboxSelection.allSelected}
                      indeterminate={outboxSelection.someSelected}
                      onChange={() =>
                        setSelectedOutboxIds((prev) => toggleAllVisibleSelection(prev, outboxIds))
                      }
                      ariaLabel="Select all outbox notifications"
                      disabled={outbox.length === 0}
                    />
                  </th>
                  <SortableTh
                    label="Job"
                    direction={outboxSort?.key === "job" ? outboxSort.direction : null}
                    onSort={() => setOutboxSort((s) => toggleSort(s, "job"))}
                    className="text-[11px] uppercase tracking-wider"
                  />
                  <SortableTh
                    label="Status"
                    direction={outboxSort?.key === "status" ? outboxSort.direction : null}
                    onSort={() => setOutboxSort((s) => toggleSort(s, "status"))}
                    className="text-[11px] uppercase tracking-wider"
                  />
                  <SortableTh
                    label="Attempts"
                    direction={outboxSort?.key === "attempt_count" ? outboxSort.direction : null}
                    onSort={() => setOutboxSort((s) => toggleSort(s, "attempt_count"))}
                    className="text-[11px] uppercase tracking-wider"
                  />
                  <SortableTh
                    label="Last error"
                    direction={outboxSort?.key === "last_error" ? outboxSort.direction : null}
                    onSort={() => setOutboxSort((s) => toggleSort(s, "last_error"))}
                    className="text-[11px] uppercase tracking-wider"
                  />
                  <SortableTh
                    label="Created (IST)"
                    direction={outboxSort?.key === "created_at" ? outboxSort.direction : null}
                    onSort={() => setOutboxSort((s) => toggleSort(s, "created_at"))}
                    className="text-[11px] uppercase tracking-wider"
                  />
                  <th scope="col" className="px-4 py-3 font-semibold text-right">
                    Action
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {loadingOutbox && outbox.length === 0 ? (
                  <TableSkeleton rows={4} cols={7} />
                ) : outbox.length === 0 ? (
                  <tr>
                    <td colSpan={7}>
                      <EmptyState
                        title="No queued notifications yet"
                        description="High-match eligible jobs automatically queue alerts here."
                      />
                    </td>
                  </tr>
                ) : (
                  outbox.map((item) => {
                    const isSelected = selectedOutboxIds.has(item.id);
                    return (
                      <tr
                        key={item.id}
                        className={`transition-colors duration-100 ${isSelected
                          ? "bg-[var(--signal-soft)]/55 hover:bg-[var(--signal-soft)]/75"
                          : "hover:bg-[var(--surface-subtle)]/50"
                          }`}
                      >
                        <td className="px-4 py-3">
                          <IndeterminateCheckbox
                            checked={isSelected}
                            onChange={() =>
                              setSelectedOutboxIds((prev) => toggleRowSelection(prev, item.id))
                            }
                            ariaLabel={`Select outbox #${item.id}`}
                          />
                        </td>
                        <td className="px-4 py-3 max-w-[260px]">
                          {item.job_posting_id ? (
                            <Link
                              href={`/jobs/${item.job_posting_id}`}
                              className="text-[var(--ink)] hover:text-[var(--signal)] hover:underline font-medium block truncate"
                              title={String(item.payload_json?.title || `Job #${item.job_posting_id}`)}
                            >
                              {String(item.payload_json?.title || `Job #${item.job_posting_id}`)}
                            </Link>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <StatusPill status={item.status} />
                        </td>
                        <td className="px-4 py-3 text-xs font-mono tabular-nums text-[var(--ink-secondary)]">
                          {item.attempt_count} / {item.max_attempts ?? 3}
                        </td>
                        <td className="px-4 py-3">
                          <ErrorDetailButton
                            error={item.last_error}
                            title={`Outbox #${item.id} error`}
                          />
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-[var(--ink-muted)] tabular-nums whitespace-nowrap">
                          {formatIST(item.created_at)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          {item.status !== "sent" && (
                            <Button
                              type="button"
                              variant="secondary"
                              size="sm"
                              onClick={() => handleRetry(item.id)}
                            >
                              <RotateCcw className="w-3 h-3" />
                              Retry
                            </Button>
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="overflow-hidden">
          <CardHeader
            title={`Delivery audit log (${logs.length})`}
            description="HTTP delivery responses from the Telegram Bot API"
            action={
              <div className="w-36">
                <Select
                  aria-label="Filter delivery logs by status"
                  value={logStatus}
                  onChange={(e) => setLogStatus(e.target.value)}
                  className="py-1.5 text-xs"
                >
                  <option value="">All statuses</option>
                  <option value="sent">Sent</option>
                  <option value="failed">Failed</option>
                </Select>
              </div>
            }
          />
          <SelectionActionBar
            selectedCount={selectedLogItems.length}
            onClear={() => setSelectedLogIds(new Set())}
          >
            <Button variant="secondary" size="sm" onClick={handleExportLogs}>
              <Download className="w-3.5 h-3.5" />
              Export CSV
            </Button>
          </SelectionActionBar>

          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-[var(--surface-subtle)] border-b border-[var(--border)] text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)]">
                <tr>
                  <th scope="col" className="px-4 py-3 w-10">
                    <IndeterminateCheckbox
                      checked={logSelection.allSelected}
                      indeterminate={logSelection.someSelected}
                      onChange={() =>
                        setSelectedLogIds((prev) => toggleAllVisibleSelection(prev, logIds))
                      }
                      ariaLabel="Select all delivery audit logs"
                      disabled={logs.length === 0}
                    />
                  </th>
                  <SortableTh
                    label="Sent at (IST)"
                    direction={logSort?.key === "sent_at" ? logSort.direction : null}
                    onSort={() => setLogSort((s) => toggleSort(s, "sent_at"))}
                    className="text-[11px] uppercase tracking-wider"
                  />
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Job / Alert
                  </th>
                  <SortableTh
                    label="Status"
                    direction={logSort?.key === "status" ? logSort.direction : null}
                    onSort={() => setLogSort((s) => toggleSort(s, "status"))}
                    className="text-[11px] uppercase tracking-wider"
                  />
                  <SortableTh
                    label="HTTP"
                    direction={logSort?.key === "http_status" ? logSort.direction : null}
                    onSort={() => setLogSort((s) => toggleSort(s, "http_status"))}
                    className="text-[11px] uppercase tracking-wider"
                  />
                  <SortableTh
                    label="Message ID"
                    direction={logSort?.key === "external_message_id" ? logSort.direction : null}
                    onSort={() => setLogSort((s) => toggleSort(s, "external_message_id"))}
                    className="text-[11px] uppercase tracking-wider"
                  />
                  <SortableTh
                    label="Error"
                    direction={logSort?.key === "error_message" ? logSort.direction : null}
                    onSort={() => setLogSort((s) => toggleSort(s, "error_message"))}
                    className="text-[11px] uppercase tracking-wider"
                  />
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {loadingLogs && logs.length === 0 ? (
                  <TableSkeleton rows={4} cols={7} />
                ) : logs.length === 0 ? (
                  <tr>
                    <td colSpan={7}>
                      <EmptyState
                        title="No delivery attempts logged yet"
                        description="Click Send test alert to verify Telegram delivery end to end."
                      />
                    </td>
                  </tr>
                ) : (
                  logs.map((log) => {
                    const isSelected = selectedLogIds.has(log.id);
                    const jobLabel =
                      log.company_name && log.job_title
                        ? `${log.company_name} — ${log.job_title}`
                        : log.job_title || (log.job_posting_id ? `Job #${log.job_posting_id}` : "Test / System alert");
                    return (
                      <tr
                        key={log.id}
                        className={`transition-colors duration-100 ${isSelected
                          ? "bg-[var(--signal-soft)]/55 hover:bg-[var(--signal-soft)]/75"
                          : "hover:bg-[var(--surface-subtle)]/50"
                          }`}
                      >
                        <td className="px-4 py-3">
                          <IndeterminateCheckbox
                            checked={isSelected}
                            onChange={() =>
                              setSelectedLogIds((prev) => toggleRowSelection(prev, log.id))
                            }
                            ariaLabel={`Select delivery log #${log.id}`}
                          />
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-[var(--ink-muted)] tabular-nums whitespace-nowrap">
                          {formatIST(log.sent_at)}
                        </td>
                        <td className="px-4 py-3 max-w-[260px]">
                          {log.job_posting_id ? (
                            <Link
                              href={`/jobs/${log.job_posting_id}`}
                              className="text-[var(--ink)] hover:text-[var(--signal)] hover:underline font-medium block truncate"
                              title={jobLabel}
                            >
                              {jobLabel}
                            </Link>
                          ) : (
                            <span className="text-xs text-[var(--ink-muted)]">{jobLabel}</span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <StatusPill status={log.status} />
                        </td>
                        <td className="px-4 py-3">
                          {log.http_status != null ? (
                            <span className="inline-flex items-center px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] font-mono text-xs tabular-nums text-[var(--ink-secondary)]">
                              HTTP {log.http_status}
                            </span>
                          ) : (
                            <span className="font-mono text-xs text-[var(--ink-muted)]">—</span>
                          )}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-[var(--ink-secondary)]">
                          {log.external_message_id || "—"}
                        </td>
                        <td className="px-4 py-3">
                          <ErrorDetailButton
                            error={log.error_message}
                            title={`Delivery log #${log.id} error`}
                          />
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="overflow-hidden">
          <CardHeader
            title={`Telegram bot commands (${commands.length})`}
            description="Interactive commands you can send directly to your configured Telegram bot"
            action={
              <StatusPill
                status={loading ? "idle" : commandsEnabled ? "online" : "paused"}
                label={loading ? "Checking..." : commandsEnabled ? "Commands enabled" : "Commands disabled"}
              />
            }
          />
          <div className="p-5">
            {loading && commands.length === 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {Array.from({ length: 4 }).map((_, i) => (
                  <Skeleton key={i} className="h-24 w-full rounded-[var(--radius-md)]" />
                ))}
              </div>
            ) : commands.length === 0 ? (
              <EmptyState
                title="No commands loaded"
                description="Refresh to load available Telegram bot commands."
              />
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {commands.map((item) => (
                  <div
                    key={item.command}
                    className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)]/40 p-3.5 space-y-1.5 hover:border-[var(--border-strong)] transition-colors"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--signal-soft)] border border-[var(--signal-border)] font-mono text-xs font-semibold text-[var(--signal-hover)]">
                        {item.command}
                      </span>
                      <span className="font-mono text-[11px] text-[var(--ink-muted)] truncate">
                        {item.syntax}
                      </span>
                    </div>
                    <p className="text-xs text-[var(--ink-secondary)] leading-relaxed">
                      {item.description}
                    </p>
                    <div className="font-mono text-[11px] text-[var(--ink-muted)] pt-0.5">
                      e.g. {item.example}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>

        <Card className="overflow-hidden">
          <CardHeader
            title={`Telegram command history (${cmdHistory.length})`}
            description="Recent interactive commands received from your Telegram chat"
            action={
              <div className="w-36">
                <Select
                  aria-label="Filter command history by status"
                  value={cmdStatus}
                  onChange={(e) => setCmdStatus(e.target.value)}
                  className="py-1.5 text-xs"
                >
                  <option value="">All statuses</option>
                  <option value="ok">OK</option>
                  <option value="unknown">Unknown</option>
                  <option value="failed">Failed</option>
                </Select>
              </div>
            }
          />
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-[var(--surface-subtle)] border-b border-[var(--border)] text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)]">
                <tr>
                  <th scope="col" className="px-4 py-3 font-semibold">Time (IST)</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Command</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Input</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Status</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Replies</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Response / Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {loadingCmdHistory && cmdHistory.length === 0 ? (
                  <TableSkeleton rows={3} cols={6} />
                ) : cmdHistory.length === 0 ? (
                  <tr>
                    <td colSpan={6}>
                      <EmptyState
                        title="No Telegram commands recorded yet"
                        description="Send /latest, /status, or /help to your Telegram bot to see command history here."
                      />
                    </td>
                  </tr>
                ) : (
                  cmdHistory.map((item) => (
                    <tr key={item.id} className="hover:bg-[var(--surface-subtle)]/50">
                      <td className="px-4 py-3 font-mono text-xs text-[var(--ink-muted)] tabular-nums whitespace-nowrap">
                        {formatIST(item.created_at)}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-[var(--signal)] whitespace-nowrap">
                        {item.command}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-[var(--ink)] max-w-[200px] truncate" title={item.raw_text}>
                        {item.raw_text}
                      </td>
                      <td className="px-4 py-3">
                        <StatusPill status={item.status === "ok" ? "sent" : item.status === "unknown" ? "warn" : "failed"} label={item.status} />
                      </td>
                      <td className="px-4 py-3 font-mono text-xs tabular-nums text-[var(--ink-secondary)]">
                        {item.replies_sent}
                      </td>
                      <td className="px-4 py-3 text-xs text-[var(--ink-secondary)] max-w-[320px]">
                        {item.error_message ? (
                          <ErrorDetailButton
                            error={item.error_message}
                            title={`Command ${item.command} error`}
                          />
                        ) : (
                          <span className="block truncate" title={item.response_preview || ""}>
                            {item.response_preview || "—"}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
