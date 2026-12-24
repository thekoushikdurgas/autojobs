"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Briefcase, Download, Pencil, RefreshCw, Save, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import { CompanyContactsPanel } from "@/components/outreach/CompanyContactsPanel";
import {
  IndeterminateCheckbox,
  SelectionActionBar,
  SortableTh,
} from "@/components/ui/DataTable";
import { ConfirmDialog, ErrorDetailButton } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  FieldLabel,
  Input,
  Select,
  Skeleton,
  StatusBanner,
  StatusPill,
  Textarea,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuthOrFetch } from "@/lib/auth";
import { formatIST } from "@/lib/format";
import {
  computeSelectionState,
  downloadCsv,
  toggleAllVisibleSelection,
  toggleRowSelection,
  toggleSort,
  type SortState,
} from "@/lib/table";
import type { Company, MonitoringRun } from "@/lib/types";

const ADAPTER_OPTIONS = [
  "nvidia",
  "google",
  "workday",
  "eightfold",
  "greenhouse",
  "lever",
  "ashby",
  "smartrecruiters",
  "generic_json",
  "generic_html",
  "playwright",
];

type RunSortKey =
  | "started_at"
  | "status"
  | "duration_ms"
  | "jobs_discovered"
  | "jobs_inserted"
  | "error_message";

function formatIntervalSeconds(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return "—";
  const total = Math.round(sec);
  if (total < 60) return `${total}s`;
  const hours = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const remSec = total % 60;
  if (hours > 0) {
    return mins > 0 ? `${hours}h ${mins}m` : `${hours}h`;
  }
  return remSec > 0 ? `${mins}m ${remSec}s` : `${mins}m`;
}

function formatNextRunRelative(
  nextRunAt: string | null | undefined,
  isEnabled: boolean,
  lastAttemptAt: string | null | undefined,
  nowMs: number,
  hasSource = true
): { primary: string; secondary: string | null; tone: "neutral" | "success" | "warning" } {
  if (!isEnabled) {
    return { primary: "Paused", secondary: "Enable monitoring to resume", tone: "warning" };
  }
  if (!hasSource) {
    return {
      primary: "No source",
      secondary: "Edit company to configure a source",
      tone: "neutral",
    };
  }
  if (!lastAttemptAt || !nextRunAt) {
    return { primary: "Due on next tick", secondary: "Awaiting first scheduled check", tone: "success" };
  }
  const targetMs = Date.parse(nextRunAt);
  if (Number.isNaN(targetMs)) {
    return { primary: "—", secondary: null, tone: "neutral" };
  }
  const diffSec = Math.round((targetMs - nowMs) / 1000);
  if (diffSec <= 0) {
    return {
      primary: "Due now",
      secondary: `Scheduled ${formatIST(nextRunAt)}`,
      tone: "success",
    };
  }
  return {
    primary: `in ${formatIntervalSeconds(diffSec)}`,
    secondary: formatIST(nextRunAt),
    tone: "neutral",
  };
}

export default function CompanyDetailPage() {
  const { isAdmin } = useAuthOrFetch();
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [company, setCompany] = useState<Company | null>(null);
  const [runs, setRuns] = useState<MonitoringRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [runsErr, setRunsErr] = useState<string | null>(null);

  const [sort, setSort] = useState<SortState<RunSortKey> | null>({
    key: "started_at",
    direction: "desc",
  });
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());

  const [editing, setEditing] = useState(false);
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [editName, setEditName] = useState("");
  const [editUrl, setEditUrl] = useState("");
  const [editSourceType, setEditSourceType] = useState("generic_html");
  const [editPollInterval, setEditPollInterval] = useState("");
  const [editConfig, setEditConfig] = useState("{}");
  const [editNotes, setEditNotes] = useState("");
  const [editEnabled, setEditEnabled] = useState(true);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  async function loadCompany(id: string) {
    setLoading(true);
    setErr(null);
    try {
      const c = await apiFetch<Company>(`/api/v1/companies/${id}`);
      setCompany(c);
      setEditName(c.name);
      setEditUrl(c.careers_url);
      setEditSourceType(c.sources[0]?.source_type || "generic_html");
      setEditPollInterval(
        c.sources[0]?.poll_interval_seconds != null
          ? String(c.sources[0].poll_interval_seconds)
          : ""
      );
      setEditConfig(JSON.stringify(c.sources[0]?.config_json || {}, null, 2));
      setEditNotes(c.notes || "");
      setEditEnabled(c.is_enabled);
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Could not load company details.");
    } finally {
      setLoading(false);
    }
  }

  async function loadRuns(id: string, activeSort: SortState<RunSortKey> | null) {
    setRunsErr(null);
    try {
      const sp = new URLSearchParams();
      sp.set("sort_by", activeSort?.key ?? "started_at");
      sp.set("sort_dir", activeSort?.direction ?? "desc");
      const r = await apiFetch<MonitoringRun[]>(`/api/v1/companies/${id}/runs?${sp.toString()}`);
      setRuns(r);
      setSelectedIds(new Set());
    } catch (error) {
      setRunsErr(
        error instanceof ApiError ? error.message : "Could not load monitoring run history."
      );
    }
  }

  useEffect(() => {
    if (!params?.id) return;
    void loadCompany(params.id);
  }, [params?.id]);

  useEffect(() => {
    if (!params?.id) return;
    void loadRuns(params.id, sort);
  }, [params?.id, sort]);

  const runIds = useMemo(() => runs.map((r) => r.id), [runs]);
  const selectionState = useMemo(
    () => computeSelectionState(runIds, selectedIds),
    [runIds, selectedIds]
  );
  const selectedRuns = useMemo(
    () => runs.filter((r) => selectedIds.has(r.id)),
    [runs, selectedIds]
  );

  function handleExportSelectedRuns() {
    downloadCsv(
      `autojobs-${(company?.name || "company").toLowerCase().replace(/\s+/g, "-")}-runs.csv`,
      ["Run ID", "Started (IST)", "Status", "Duration (ms)", "Discovered", "New", "Updated", "Closed", "Reposted", "Error"],
      selectedRuns.map((r) => [
        r.id,
        formatIST(r.started_at),
        r.status,
        r.duration_ms ?? "",
        r.jobs_discovered,
        r.jobs_inserted,
        r.jobs_updated,
        r.jobs_closed,
        r.jobs_reposted,
        r.error_message || "",
      ])
    );
    toast.success(`Exported ${selectedRuns.length} monitoring runs to CSV.`);
  }

  async function handleSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!company) return;
    setErr(null);
    let parsedConfig: Record<string, unknown> = {};
    if (editConfig.trim()) {
      try {
        parsedConfig = JSON.parse(editConfig);
      } catch {
        setErr("Adapter Config JSON must be valid JSON.");
        return;
      }
    }
    let parsedInterval: number | undefined;
    if (editPollInterval.trim()) {
      const n = Number(editPollInterval.trim());
      if (!Number.isInteger(n) || n < 30 || n > 86400) {
        setErr("Poll interval must be a whole number between 30 and 86400 seconds.");
        return;
      }
      parsedInterval = n;
    }
    try {
      const payload: Record<string, unknown> = {
        name: editName,
        careers_url: editUrl,
        source_type: editSourceType,
        config_json: parsedConfig,
        notes: editNotes || null,
        is_enabled: editEnabled,
      };
      if (parsedInterval !== undefined) {
        payload.poll_interval_seconds = parsedInterval;
      }
      const updated = await apiFetch<Company>(`/api/v1/companies/${company.id}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setCompany(updated);
      setEditPollInterval(
        updated.sources[0]?.poll_interval_seconds != null
          ? String(updated.sources[0].poll_interval_seconds)
          : ""
      );
      setEditConfig(JSON.stringify(updated.sources[0]?.config_json || {}, null, 2));
      setEditing(false);
      toast.success("Company settings updated.");
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to update company.");
    }
  }

  async function handleCheckNow() {
    if (!company) return;
    try {
      await apiFetch(`/api/v1/companies/${company.id}/check-now`, { method: "POST" });
      toast.success(`Monitoring check queued for ${company.name}.`);
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Failed to queue monitoring check.");
    }
  }

  async function handleConfirmDelete() {
    if (!company) return;
    setDeleting(true);
    try {
      await apiFetch(`/api/v1/companies/${company.id}`, { method: "DELETE" });
      toast.success(`Deleted ${company.name}.`);
      router.push("/companies");
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Failed to delete company.");
      setDeleting(false);
      setConfirmDeleteOpen(false);
    }
  }

  return (
    <AppShell
      title={company ? company.name : "Company details"}
      subtitle={company?.careers_url}
      actions={
        <>
          <Link href="/companies" className={buttonClasses("secondary", "sm")}>
            <ArrowLeft className="w-3.5 h-3.5" />
            Back
          </Link>
          {company && (
            <>
              <Link
                href={`/jobs?company_id=${company.id}`}
                className={buttonClasses("secondary", "sm")}
              >
                <Briefcase className="w-3.5 h-3.5" />
                View jobs
              </Link>
              {isAdmin && (
                <>
                  <Button variant="secondary" size="sm" onClick={() => setEditing((v) => !v)}>
                    {editing ? <X className="w-3.5 h-3.5" /> : <Pencil className="w-3.5 h-3.5" />}
                    {editing ? "Close edit" : "Edit"}
                  </Button>
                  <Button variant="primary" size="sm" onClick={handleCheckNow}>
                    <RefreshCw className="w-3.5 h-3.5" />
                    Check now
                  </Button>
                  <Button variant="danger" size="sm" onClick={() => setConfirmDeleteOpen(true)}>
                    <Trash2 className="w-3.5 h-3.5" />
                    Delete
                  </Button>
                </>
              )}
            </>
          )}
        </>
      }
    >
      {err && (
        <StatusBanner tone="danger" className="mb-5">
          {err}
        </StatusBanner>
      )}

      {loading && !company ? (
        <div className="space-y-6">
          <Card className="p-5 grid grid-cols-1 md:grid-cols-3 gap-4">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </Card>
          <Card className="p-5 space-y-3">
            <Skeleton className="h-5 w-48" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </Card>
        </div>
      ) : (
        company && (
          <div className="space-y-6">
            {editing && (
              <Card className="ring-1 ring-[var(--signal-border)]">
                <CardHeader
                  title="Edit company and source configuration"
                  description="Update adapter settings, URL, or monitoring status"
                />
                <form onSubmit={handleSaveEdit} className="p-5 space-y-4">
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div>
                      <FieldLabel htmlFor="edit-name">Company name</FieldLabel>
                      <Input
                        id="edit-name"
                        required
                        value={editName}
                        onChange={(e) => setEditName(e.target.value)}
                      />
                    </div>
                    <div>
                      <FieldLabel htmlFor="edit-url">Careers URL</FieldLabel>
                      <Input
                        id="edit-url"
                        required
                        type="url"
                        value={editUrl}
                        onChange={(e) => setEditUrl(e.target.value)}
                      />
                    </div>
                    <div>
                      <FieldLabel htmlFor="edit-adapter">Adapter type</FieldLabel>
                      <Select
                        id="edit-adapter"
                        value={editSourceType}
                        onChange={(e) => setEditSourceType(e.target.value)}
                      >
                        {ADAPTER_OPTIONS.map((opt) => (
                          <option key={opt} value={opt}>
                            {opt}
                          </option>
                        ))}
                      </Select>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div>
                      <FieldLabel htmlFor="edit-poll-interval">
                        Scrape interval (seconds, 30–86400)
                      </FieldLabel>
                      <Input
                        id="edit-poll-interval"
                        type="number"
                        min={30}
                        max={86400}
                        placeholder="Global default"
                        value={editPollInterval}
                        onChange={(e) => setEditPollInterval(e.target.value)}
                      />
                    </div>
                    <div>
                      <FieldLabel htmlFor="edit-notes">Notes</FieldLabel>
                      <Input
                        id="edit-notes"
                        value={editNotes}
                        onChange={(e) => setEditNotes(e.target.value)}
                      />
                    </div>
                    <div className="flex items-end pb-2">
                      <label className="flex items-center gap-2 text-sm text-[var(--ink-secondary)] cursor-pointer select-none">
                        <input
                          type="checkbox"
                          checked={editEnabled}
                          onChange={(e) => setEditEnabled(e.target.checked)}
                          className="accent-[var(--signal)] w-4 h-4"
                        />
                        Monitoring enabled
                      </label>
                    </div>
                  </div>

                  <div>
                    <FieldLabel htmlFor="edit-config">Adapter config JSON</FieldLabel>
                    <Textarea
                      id="edit-config"
                      rows={4}
                      value={editConfig}
                      onChange={(e) => setEditConfig(e.target.value)}
                      className="font-mono text-xs"
                    />
                  </div>

                  <div className="flex justify-end gap-2">
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={() => setEditing(false)}
                    >
                      Cancel
                    </Button>
                    <Button type="submit" variant="primary" size="sm">
                      <Save className="w-3.5 h-3.5" />
                      Save changes
                    </Button>
                  </div>
                </form>
              </Card>
            )}

            {(() => {
              const primarySource = company.sources[0];
              const effectiveSec = primarySource?.effective_interval_seconds ?? null;
              const baseSec =
                primarySource?.poll_interval_seconds ??
                primarySource?.base_interval_seconds ??
                null;
              const mult = primarySource?.backoff_multiplier ?? 1;
              const streak = primarySource?.unproductive_streak ?? 0;
              const hasSource = Boolean(primarySource);
              const isMonitoringActive = Boolean(company.is_enabled && primarySource?.is_enabled);
              const nextRun = formatNextRunRelative(
                primarySource?.next_run_at,
                Boolean(company.is_enabled && (primarySource ? primarySource.is_enabled : true)),
                primarySource?.last_attempt_at,
                nowMs,
                hasSource
              );

              return (
                <Card className="p-5 grid grid-cols-1 md:grid-cols-3 gap-5 text-sm">
                  <div>
                    <div className="text-xs text-[var(--ink-muted)]">Adapter type</div>
                    <div className="font-mono font-medium text-[var(--ink)] mt-1">
                      {primarySource?.source_type || "—"}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-[var(--ink-muted)]">Last attempt / success</div>
                    <div className="font-mono text-xs text-[var(--ink)] tabular-nums mt-1.5">
                      {formatIST(primarySource?.last_attempt_at)}
                      <span className="mx-1.5 text-[var(--border-strong)]">/</span>
                      {formatIST(primarySource?.last_success_at)}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-[var(--ink-muted)]">Consecutive failures</div>
                    <div className="font-semibold text-[var(--ink)] tabular-nums mt-1">
                      {primarySource?.consecutive_failures ?? 0}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-[var(--ink-muted)]">Scrape interval</div>
                    <div className="flex flex-wrap items-center gap-2 mt-1">
                      <span className="font-mono font-medium text-[var(--ink)] tabular-nums">
                        {formatIntervalSeconds(effectiveSec)}
                      </span>
                      {effectiveSec != null && (
                        <span className="text-xs text-[var(--ink-muted)] tabular-nums">
                          ({effectiveSec}s)
                        </span>
                      )}
                      {mult > 1 ? (
                        <StatusPill
                          status="running"
                          label={`${mult}× backoff${streak > 0 ? ` · streak ${streak}` : ""}`}
                        />
                      ) : (
                        <StatusPill
                          status="default"
                          label={primarySource?.poll_interval_seconds != null ? "custom 1×" : "1× default"}
                        />
                      )}
                    </div>
                    {baseSec != null && effectiveSec != null && effectiveSec !== baseSec && (
                      <div className="text-[11px] text-[var(--ink-muted)] mt-1 tabular-nums">
                        Base: {formatIntervalSeconds(baseSec)} ({baseSec}s)
                      </div>
                    )}
                  </div>
                  <div>
                    <div className="text-xs text-[var(--ink-muted)]">Next run</div>
                    <div className="flex items-center gap-2 mt-1">
                      <span className="font-mono font-medium text-[var(--ink)] tabular-nums">
                        {nextRun.primary}
                      </span>
                      {nextRun.tone !== "neutral" && (
                        <StatusPill
                          status={nextRun.tone === "warning" ? "paused" : "active"}
                          label={nextRun.tone === "warning" ? "paused" : "ready"}
                        />
                      )}
                    </div>
                    {nextRun.secondary && (
                      <div className="font-mono text-[11px] text-[var(--ink-muted)] mt-1 tabular-nums">
                        {nextRun.secondary}
                      </div>
                    )}
                  </div>
                  <div>
                    <div className="text-xs text-[var(--ink-muted)]">Monitoring status</div>
                    <div className="flex flex-wrap items-center gap-2 mt-1">
                      <StatusPill
                        status={!hasSource && company.is_enabled ? "default" : isMonitoringActive ? "active" : "paused"}
                        label={
                          !company.is_enabled
                            ? "Paused"
                            : !hasSource
                              ? "No source"
                              : primarySource?.is_enabled
                                ? "Active"
                                : "Paused"
                        }
                      />
                      {streak > 0 && mult === 1 && (
                        <span className="text-xs text-[var(--ink-muted)] tabular-nums">
                          unproductive streak: {streak}/5
                        </span>
                      )}
                    </div>
                  </div>
                  {company.notes && (
                    <div className="md:col-span-3 text-xs text-[var(--ink-secondary)] pt-2 border-t border-[var(--border)]">
                      Notes: {company.notes}
                    </div>
                  )}
                  {primarySource?.last_error && (
                    <div className="md:col-span-3">
                      <StatusBanner tone="danger" className="text-xs py-2.5 [overflow-wrap:anywhere]">
                        Last error: {primarySource.last_error}
                      </StatusBanner>
                    </div>
                  )}
                </Card>
              );
            })()}

            <CompanyContactsPanel companyId={company.id} companyName={company.name} />

            <Card className="overflow-hidden">
              <CardHeader
                title="Monitoring run history"
                description="Recent poll results and job delta counts for this company"
              />
              {runsErr && (
                <StatusBanner tone="danger" className="mx-5 mt-4">
                  {runsErr}
                </StatusBanner>
              )}
              <SelectionActionBar
                selectedCount={selectedRuns.length}
                onClear={() => setSelectedIds(new Set())}
              >
                <Button variant="secondary" size="sm" onClick={handleExportSelectedRuns}>
                  <Download className="w-3.5 h-3.5" />
                  Export CSV
                </Button>
              </SelectionActionBar>

              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="bg-[var(--surface-subtle)] text-xs font-medium text-[var(--ink-secondary)] border-b border-[var(--border)]">
                    <tr>
                      <th scope="col" className="px-4 py-3 w-10">
                        <IndeterminateCheckbox
                          checked={selectionState.allSelected}
                          indeterminate={selectionState.someSelected}
                          onChange={() =>
                            setSelectedIds((prev) => toggleAllVisibleSelection(prev, runIds))
                          }
                          ariaLabel="Select all monitoring runs"
                          disabled={runs.length === 0}
                        />
                      </th>
                      <SortableTh
                        label="Started (IST)"
                        direction={sort?.key === "started_at" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "started_at"))}
                      />
                      <SortableTh
                        label="Status"
                        direction={sort?.key === "status" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "status"))}
                      />
                      <SortableTh
                        label="Duration"
                        direction={sort?.key === "duration_ms" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "duration_ms"))}
                      />
                      <SortableTh
                        label="Discovered"
                        direction={sort?.key === "jobs_discovered" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "jobs_discovered"))}
                      />
                      <SortableTh
                        label="New / Updated / Closed / Repost"
                        direction={sort?.key === "jobs_inserted" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "jobs_inserted"))}
                      />
                      <SortableTh
                        label="Error"
                        direction={sort?.key === "error_message" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "error_message"))}
                      />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {runs.length === 0 ? (
                      <tr>
                        <td colSpan={7}>
                          <EmptyState
                            title="No runs recorded yet"
                            description="Click Check now to queue an immediate monitoring poll."
                          />
                        </td>
                      </tr>
                    ) : (
                      runs.map((r) => {
                        const isSelected = selectedIds.has(r.id);
                        return (
                          <tr
                            key={r.id}
                            className={`transition-colors duration-100 ${isSelected
                                ? "bg-[var(--signal-soft)]/55 hover:bg-[var(--signal-soft)]/75"
                                : "hover:bg-[var(--surface-subtle)]/50"
                              }`}
                          >
                            <td className="px-4 py-3">
                              <IndeterminateCheckbox
                                checked={isSelected}
                                onChange={() =>
                                  setSelectedIds((prev) => toggleRowSelection(prev, r.id))
                                }
                                ariaLabel={`Select run #${r.id}`}
                              />
                            </td>
                            <td className="px-4 py-3 font-mono text-xs text-[var(--ink-muted)] tabular-nums whitespace-nowrap">
                              {formatIST(r.started_at)}
                            </td>
                            <td className="px-4 py-3">
                              <StatusPill status={r.status} />
                            </td>
                            <td className="px-4 py-3 font-mono text-xs text-[var(--ink-secondary)] tabular-nums whitespace-nowrap">
                              {r.duration_ms != null ? `${r.duration_ms} ms` : "—"}
                            </td>
                            <td className="px-4 py-3 font-medium text-[var(--ink)] tabular-nums">
                              {r.jobs_discovered}
                            </td>
                            <td className="px-4 py-3 font-mono text-xs text-[var(--ink-secondary)] tabular-nums whitespace-nowrap">
                              +{r.jobs_inserted} / ~{r.jobs_updated} / -{r.jobs_closed} / ↻
                              {r.jobs_reposted}
                            </td>
                            <td className="px-4 py-3">
                              <ErrorDetailButton
                                error={r.error_message}
                                title={`Run #${r.id} error`}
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
          </div>
        )
      )}

      <ConfirmDialog
        open={confirmDeleteOpen}
        onClose={() => setConfirmDeleteOpen(false)}
        onConfirm={handleConfirmDelete}
        title={`Delete ${company?.name || "company"}?`}
        description="This permanently removes the company source and all of its stored jobs and monitoring history."
        confirmLabel="Delete company"
        tone="danger"
        busy={deleting}
      />
    </AppShell>
  );
}
