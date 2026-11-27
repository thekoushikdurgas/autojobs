"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Download, RefreshCw, RotateCcw, Send } from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import {
  IndeterminateCheckbox,
  SelectionActionBar,
  SortableTh,
} from "@/components/ui/DataTable";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  Select,
  StatusBanner,
  StatusPill,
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
import type { NotificationLog, NotificationOutbox } from "@/lib/types";

type OutboxSortKey = "job" | "status" | "attempt_count" | "last_error" | "created_at";
type LogSortKey = "sent_at" | "status" | "http_status" | "external_message_id" | "error_message";

export default function NotificationsPage() {
  const [logs, setLogs] = useState<NotificationLog[]>([]);
  const [outbox, setOutbox] = useState<NotificationOutbox[]>([]);
  const [outboxStatus, setOutboxStatus] = useState("");
  const [logStatus, setLogStatus] = useState("");
  const [cfg, setCfg] = useState<{
    telegram_token_configured: boolean;
    telegram_chat_id_configured: boolean;
  } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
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

  async function loadOutbox() {
    const sp = new URLSearchParams();
    if (outboxStatus) sp.set("status", outboxStatus);
    sp.set("sort_by", outboxSort?.key ?? "created_at");
    sp.set("sort_dir", outboxSort?.direction ?? "desc");
    const o = await apiFetch<NotificationOutbox[]>(`/api/v1/notifications/outbox?${sp.toString()}`);
    setOutbox(o);
    setSelectedOutboxIds(new Set());
  }

  async function loadLogs() {
    const sp = new URLSearchParams();
    if (logStatus) sp.set("status", logStatus);
    sp.set("sort_by", logSort?.key ?? "sent_at");
    sp.set("sort_dir", logSort?.direction ?? "desc");
    const l = await apiFetch<NotificationLog[]>(`/api/v1/notifications/logs?${sp.toString()}`);
    setLogs(l);
    setSelectedLogIds(new Set());
  }

  async function load() {
    setLoading(true);
    try {
      const [, , c] = await Promise.all([
        loadLogs(),
        loadOutbox(),
        apiFetch<{ telegram_token_configured: boolean; telegram_chat_id_configured: boolean }>(
          "/api/v1/notifications/config-status"
        ),
      ]);
      setCfg(c);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    apiFetch<{ telegram_token_configured: boolean; telegram_chat_id_configured: boolean }>(
      "/api/v1/notifications/config-status"
    )
      .then(setCfg)
      .catch(() => { });
  }, []);

  useEffect(() => {
    setLoading(true);
    loadOutbox().finally(() => setLoading(false));
  }, [outboxStatus, outboxSort]);

  useEffect(() => {
    setLoading(true);
    loadLogs().finally(() => setLoading(false));
  }, [logStatus, logSort]);

  const sortedOutbox = outbox;
  const sortedLogs = logs;

  const outboxIds = useMemo(() => sortedOutbox.map((i) => i.id), [sortedOutbox]);
  const outboxSelection = useMemo(
    () => computeSelectionState(outboxIds, selectedOutboxIds),
    [outboxIds, selectedOutboxIds]
  );
  const selectedOutboxItems = useMemo(
    () => sortedOutbox.filter((i) => selectedOutboxIds.has(i.id)),
    [sortedOutbox, selectedOutboxIds]
  );
  const retryableSelected = useMemo(
    () => selectedOutboxItems.filter((i) => i.status !== "sent"),
    [selectedOutboxItems]
  );

  const logIds = useMemo(() => sortedLogs.map((l) => l.id), [sortedLogs]);
  const logSelection = useMemo(
    () => computeSelectionState(logIds, selectedLogIds),
    [logIds, selectedLogIds]
  );
  const selectedLogItems = useMemo(
    () => sortedLogs.filter((l) => selectedLogIds.has(l.id)),
    [sortedLogs, selectedLogIds]
  );

  async function handleTest() {
    setMsg(null);
    setErr(null);
    try {
      await apiFetch("/api/v1/notifications/test", { method: "POST" });
      setMsg("Test Telegram alert sent successfully.");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to send test alert.");
    }
  }

  async function handleRetry(id: number) {
    setErr(null);
    await apiFetch(`/api/v1/notifications/outbox/${id}/retry`, { method: "POST" });
    setMsg(`Queued retry for outbox #${id}.`);
    await load();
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
      setMsg(`Queued retry for ${retryableSelected.length} selected outbox items.`);
      await load();
    } finally {
      setBulkBusy(false);
    }
  }

  function handleExportOutbox() {
    downloadCsv(
      "autojobs-notification-outbox.csv",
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
  }

  function handleExportLogs() {
    downloadCsv(
      "autojobs-notification-logs.csv",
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
  }

  return (
    <AppShell
      title="Telegram notifications"
      subtitle="Idempotent outbox queue and Telegram Bot API delivery history"
      actions={
        <>
          <Button variant="secondary" size="sm" onClick={load} disabled={loading}>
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

      {msg && (
        <StatusBanner tone="info" className="mb-5">
          {msg}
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
            }
          />
          <SelectionActionBar
            selectedCount={selectedOutboxItems.length}
            onClear={() => setSelectedOutboxIds(new Set())}
          >
            {retryableSelected.length > 0 && (
              <Button
                variant="secondary"
                size="sm"
                disabled={bulkBusy}
                onClick={handleBulkRetry}
              >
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
              <thead className="bg-[var(--surface-subtle)] border-b border-[var(--border)] text-xs font-medium text-[var(--ink-secondary)]">
                <tr>
                  <th scope="col" className="px-4 py-3 w-10">
                    <IndeterminateCheckbox
                      checked={outboxSelection.allSelected}
                      indeterminate={outboxSelection.someSelected}
                      onChange={() =>
                        setSelectedOutboxIds((prev) => toggleAllVisibleSelection(prev, outboxIds))
                      }
                      ariaLabel="Select all outbox notifications"
                      disabled={sortedOutbox.length === 0}
                    />
                  </th>
                  <SortableTh
                    label="Job"
                    direction={outboxSort?.key === "job" ? outboxSort.direction : null}
                    onSort={() => setOutboxSort((s) => toggleSort(s, "job"))}
                  />
                  <SortableTh
                    label="Status"
                    direction={outboxSort?.key === "status" ? outboxSort.direction : null}
                    onSort={() => setOutboxSort((s) => toggleSort(s, "status"))}
                  />
                  <SortableTh
                    label="Attempts"
                    direction={outboxSort?.key === "attempt_count" ? outboxSort.direction : null}
                    onSort={() => setOutboxSort((s) => toggleSort(s, "attempt_count"))}
                  />
                  <SortableTh
                    label="Last error"
                    direction={outboxSort?.key === "last_error" ? outboxSort.direction : null}
                    onSort={() => setOutboxSort((s) => toggleSort(s, "last_error"))}
                  />
                  <SortableTh
                    label="Created (IST)"
                    direction={outboxSort?.key === "created_at" ? outboxSort.direction : null}
                    onSort={() => setOutboxSort((s) => toggleSort(s, "created_at"))}
                  />
                  <th scope="col" className="px-4 py-3 font-medium text-right">
                    Action
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {sortedOutbox.length === 0 ? (
                  <tr>
                    <td colSpan={7}>
                      <EmptyState
                        title="No queued notifications yet"
                        description="High-match eligible jobs automatically queue alerts here."
                      />
                    </td>
                  </tr>
                ) : (
                  sortedOutbox.map((item) => {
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
                        <td className="px-4 py-3">
                          {item.job_posting_id ? (
                            <Link
                              href={`/jobs/${item.job_posting_id}`}
                              className="text-[var(--ink)] hover:text-[var(--signal)] hover:underline font-medium"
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
                          {item.attempt_count}
                        </td>
                        <td className="px-4 py-3 text-xs text-[var(--status-danger)] max-w-xs truncate">
                          {item.last_error || "—"}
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
              <thead className="bg-[var(--surface-subtle)] border-b border-[var(--border)] text-xs font-medium text-[var(--ink-secondary)]">
                <tr>
                  <th scope="col" className="px-4 py-3 w-10">
                    <IndeterminateCheckbox
                      checked={logSelection.allSelected}
                      indeterminate={logSelection.someSelected}
                      onChange={() =>
                        setSelectedLogIds((prev) => toggleAllVisibleSelection(prev, logIds))
                      }
                      ariaLabel="Select all delivery audit logs"
                      disabled={sortedLogs.length === 0}
                    />
                  </th>
                  <SortableTh
                    label="Sent at (IST)"
                    direction={logSort?.key === "sent_at" ? logSort.direction : null}
                    onSort={() => setLogSort((s) => toggleSort(s, "sent_at"))}
                  />
                  <SortableTh
                    label="Status"
                    direction={logSort?.key === "status" ? logSort.direction : null}
                    onSort={() => setLogSort((s) => toggleSort(s, "status"))}
                  />
                  <SortableTh
                    label="HTTP"
                    direction={logSort?.key === "http_status" ? logSort.direction : null}
                    onSort={() => setLogSort((s) => toggleSort(s, "http_status"))}
                  />
                  <SortableTh
                    label="Message ID"
                    direction={logSort?.key === "external_message_id" ? logSort.direction : null}
                    onSort={() => setLogSort((s) => toggleSort(s, "external_message_id"))}
                  />
                  <SortableTh
                    label="Error"
                    direction={logSort?.key === "error_message" ? logSort.direction : null}
                    onSort={() => setLogSort((s) => toggleSort(s, "error_message"))}
                  />
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {sortedLogs.length === 0 ? (
                  <tr>
                    <td colSpan={6}>
                      <EmptyState
                        title="No delivery attempts logged yet"
                        description="Click Send test alert to verify Telegram delivery end to end."
                      />
                    </td>
                  </tr>
                ) : (
                  sortedLogs.map((log) => {
                    const isSelected = selectedLogIds.has(log.id);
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
                        <td className="px-4 py-3">
                          <StatusPill status={log.status} />
                        </td>
                        <td className="px-4 py-3 font-mono text-xs tabular-nums text-[var(--ink-secondary)]">
                          {log.http_status ?? "—"}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-[var(--ink-secondary)]">
                          {log.external_message_id || "—"}
                        </td>
                        <td className="px-4 py-3 text-xs text-[var(--status-danger)] max-w-xs truncate">
                          {log.error_message || "—"}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
