"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  Briefcase,
  Compass,
  Download,
  Pause,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Save,
  Trash2,
  X,
} from "lucide-react";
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
import {
  ApiError,
  addCompanySource,
  apiFetch,
  deleteCompanySource,
  discoverCompanySources,
  fetchCompanyQualityMetrics,
  updateCompanySource,
} from "@/lib/api";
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
import type {
  Company,
  CompanyQualityMetric,
  CompanySource,
  DiscoverCompanySourcesResponse,
  DiscoveredCareerSource,
  MonitoringRun,
} from "@/lib/types";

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
  const [qualityMetric, setQualityMetric] = useState<CompanyQualityMetric | null>(null);
  const [avgHighMatchPct, setAvgHighMatchPct] = useState<number | null>(null);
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
  const [editNotes, setEditNotes] = useState("");
  const [editEnabled, setEditEnabled] = useState(true);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  // Multi-source CRUD & discovery state
  const [showAddSource, setShowAddSource] = useState(false);
  const [newSourceUrl, setNewSourceUrl] = useState("");
  const [newSourceType, setNewSourceType] = useState("");
  const [newSourcePollInterval, setNewSourcePollInterval] = useState("");
  const [newSourceConfig, setNewSourceConfig] = useState("{}");
  const [newSourceEnabled, setNewSourceEnabled] = useState(true);
  const [sourceSaving, setSourceSaving] = useState(false);
  const [sourceErr, setSourceErr] = useState<string | null>(null);

  const [editingSourceId, setEditingSourceId] = useState<number | null>(null);
  const [editSrcUrl, setEditSrcUrl] = useState("");
  const [editSrcType, setEditSrcType] = useState("generic_html");
  const [editSrcPollInterval, setEditSrcPollInterval] = useState("");
  const [editSrcConfig, setEditSrcConfig] = useState("{}");
  const [editSrcEnabled, setEditSrcEnabled] = useState(true);

  const [deleteSourceTarget, setDeleteSourceTarget] = useState<CompanySource | null>(null);
  const [deletingSource, setDeletingSource] = useState(false);

  const [discovering, setDiscovering] = useState(false);
  const [discoveryReport, setDiscoveryReport] = useState<DiscoverCompanySourcesResponse | null>(
    null
  );
  const [addingDiscoveredUrl, setAddingDiscoveredUrl] = useState<string | null>(null);

  useEffect(() => {
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  async function loadCompany(id: string) {
    setLoading(true);
    setErr(null);
    try {
      const [companyRes, metricsRes] = await Promise.allSettled([
        apiFetch<Company>(`/api/v1/companies/${id}`),
        fetchCompanyQualityMetrics(),
      ]);
      if (companyRes.status === "fulfilled") {
        const c = companyRes.value;
        setCompany(c);
        setEditName(c.name);
        setEditUrl(c.careers_url);
        setEditNotes(c.notes || "");
        setEditEnabled(c.is_enabled);
      } else {
        const error = companyRes.reason;
        setErr(error instanceof ApiError ? error.message : "Could not load company details.");
      }
      if (metricsRes.status === "fulfilled") {
        const match = metricsRes.value.find((m) => m.company_id === Number(id)) ?? null;
        setQualityMetric(match);
        const withEligible = metricsRes.value.filter((m) => m.eligible_jobs > 0);
        if (withEligible.length > 0) {
          const totalPct = withEligible.reduce((acc, m) => acc + m.high_match_60_pct, 0);
          setAvgHighMatchPct(totalPct / withEligible.length);
        } else {
          setAvgHighMatchPct(null);
        }
      }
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
      `infrahirejobs-${(company?.name || "company").toLowerCase().replace(/\s+/g, "-")}-runs.csv`,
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
    try {
      const updated = await apiFetch<Company>(`/api/v1/companies/${company.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName,
          careers_url: editUrl,
          notes: editNotes || null,
          is_enabled: editEnabled,
        }),
      });
      setCompany(updated);
      setEditing(false);
      toast.success("Company settings updated.");
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to update company.");
    }
  }

  function startEditSource(src: CompanySource) {
    setSourceErr(null);
    setEditingSourceId(src.id);
    setEditSrcUrl(src.source_url);
    setEditSrcType(src.source_type || "generic_html");
    setEditSrcPollInterval(src.poll_interval_seconds != null ? String(src.poll_interval_seconds) : "");
    setEditSrcConfig(JSON.stringify(src.config_json || {}, null, 2));
    setEditSrcEnabled(src.is_enabled);
  }

  function parseSourceFormInputs(
    pollIntervalText: string,
    configText: string
  ): { parsedConfig: Record<string, unknown>; parsedInterval: number | null } | null {
    let parsedConfig: Record<string, unknown> = {};
    if (configText.trim()) {
      try {
        parsedConfig = JSON.parse(configText);
      } catch {
        setSourceErr("Adapter Config JSON must be valid JSON.");
        return null;
      }
    }
    let parsedInterval: number | null = null;
    if (pollIntervalText.trim()) {
      const n = Number(pollIntervalText.trim());
      if (!Number.isInteger(n) || n < 30 || n > 86400) {
        setSourceErr("Poll interval must be a whole number between 30 and 86400 seconds.");
        return null;
      }
      parsedInterval = n;
    }
    return { parsedConfig, parsedInterval };
  }

  async function handleAddSource(e: React.FormEvent) {
    e.preventDefault();
    if (!company) return;
    setSourceErr(null);
    const parsed = parseSourceFormInputs(newSourcePollInterval, newSourceConfig);
    if (!parsed) return;
    setSourceSaving(true);
    try {
      await addCompanySource(company.id, {
        source_url: newSourceUrl,
        source_type: newSourceType || null,
        config_json: parsed.parsedConfig,
        poll_interval_seconds: parsed.parsedInterval,
        is_enabled: newSourceEnabled,
      });
      setNewSourceUrl("");
      setNewSourceType("");
      setNewSourcePollInterval("");
      setNewSourceConfig("{}");
      setNewSourceEnabled(true);
      setShowAddSource(false);
      toast.success("Career source added.");
      await loadCompany(String(company.id));
    } catch (error) {
      setSourceErr(error instanceof ApiError ? error.message : "Failed to add career source.");
    } finally {
      setSourceSaving(false);
    }
  }

  async function handleSaveSourceEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!company || editingSourceId === null) return;
    setSourceErr(null);
    const parsed = parseSourceFormInputs(editSrcPollInterval, editSrcConfig);
    if (!parsed) return;
    setSourceSaving(true);
    try {
      await updateCompanySource(company.id, editingSourceId, {
        source_url: editSrcUrl,
        source_type: editSrcType,
        config_json: parsed.parsedConfig,
        poll_interval_seconds: parsed.parsedInterval,
        is_enabled: editSrcEnabled,
      });
      setEditingSourceId(null);
      toast.success("Career source updated.");
      await loadCompany(String(company.id));
    } catch (error) {
      setSourceErr(error instanceof ApiError ? error.message : "Failed to update career source.");
    } finally {
      setSourceSaving(false);
    }
  }

  async function handleToggleSourceEnabled(src: CompanySource) {
    if (!company) return;
    try {
      await updateCompanySource(company.id, src.id, { is_enabled: !src.is_enabled });
      toast.success(`${src.is_enabled ? "Paused" : "Resumed"} ${src.source_type} source.`);
      await loadCompany(String(company.id));
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Failed to update source status.");
    }
  }

  async function handleConfirmDeleteSource() {
    if (!company || !deleteSourceTarget) return;
    setDeletingSource(true);
    try {
      await deleteCompanySource(company.id, deleteSourceTarget.id);
      toast.success(`Deleted ${deleteSourceTarget.source_type} source.`);
      setDeleteSourceTarget(null);
      await loadCompany(String(company.id));
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Failed to delete source.");
    } finally {
      setDeletingSource(false);
    }
  }

  async function handleDiscoverSources() {
    if (!company) return;
    setDiscovering(true);
    setSourceErr(null);
    try {
      const res = await discoverCompanySources(company.id, false);
      setDiscoveryReport(res);
      if (res.discovered.length === 0) {
        toast.info("No additional career sources discovered.");
      } else {
        toast.success(`Discovered ${res.discovered.length} candidate career ${res.discovered.length === 1 ? "source" : "sources"}.`);
      }
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Failed to discover career sources.");
    } finally {
      setDiscovering(false);
    }
  }

  async function handleAddDiscoveredSource(candidate: DiscoveredCareerSource) {
    if (!company) return;
    setAddingDiscoveredUrl(candidate.source_url);
    try {
      await addCompanySource(company.id, {
        source_url: candidate.source_url,
        source_type: candidate.source_type,
        is_enabled: true,
      });
      toast.success(`Added ${candidate.source_type} source.`);
      await loadCompany(String(company.id));
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Failed to add discovered source.");
    } finally {
      setAddingDiscoveredUrl(null);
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
        company ? (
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
        ) : undefined
      }
    >
      {err && (
        <StatusBanner tone="danger" className="mb-5">
          {err}
        </StatusBanner>
      )}

      <div className="mb-4">
        <Link
          href="/companies"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--signal)] transition-colors"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to Companies
        </Link>
      </div>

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
                  title="Edit company details"
                  description="Update company name, primary careers URL, notes, or overall monitoring status"
                />
                <form onSubmit={handleSaveEdit} className="p-5 space-y-4">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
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
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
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

            {/* Company Identity Strip */}
            <div className="flex flex-wrap items-center gap-3.5">
              <div className="w-11 h-11 rounded-[var(--radius-md)] bg-[var(--signal-soft)] border border-[var(--signal-border)] text-[var(--signal-hover)] font-mono text-sm font-semibold flex items-center justify-center shrink-0">
                {company.name.slice(0, 2).toUpperCase()}
              </div>
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-base font-semibold text-[var(--ink)]">
                    {company.name}
                  </span>
                  <StatusPill
                    status={
                      !company.is_enabled
                        ? "paused"
                        : company.sources.length === 0
                          ? "default"
                          : "active"
                    }
                    label={
                      !company.is_enabled
                        ? "Paused"
                        : company.sources.length === 0
                          ? "No source"
                          : "Active"
                    }
                  />
                </div>
                <div className="text-xs text-[var(--ink-muted)] mt-0.5 tabular-nums">
                  {company.sources.length} {company.sources.length === 1 ? "source" : "sources"} ·{" "}
                  {(company.total_jobs_count ?? 0).toLocaleString()} total tracked
                </div>
              </div>
            </div>

            {/* Company Quality Metrics & Summary */}
            <Card className="p-5 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-5 md:gap-0 md:divide-x md:divide-[var(--border)] text-sm">
              <div className="md:pr-5">
                <div className="text-xs font-medium text-[var(--ink-muted)]">Monitoring status</div>
                <div className="flex flex-wrap items-center gap-2 mt-2">
                  <StatusPill
                    status={
                      !company.is_enabled
                        ? "paused"
                        : company.sources.length === 0
                          ? "default"
                          : "active"
                    }
                    label={
                      !company.is_enabled
                        ? "Paused"
                        : company.sources.length === 0
                          ? "No source"
                          : "Active"
                    }
                  />
                  <span className="text-xs text-[var(--ink-muted)] tabular-nums">
                    {company.sources.length}{" "}
                    {company.sources.length === 1 ? "source" : "sources"}
                  </span>
                </div>
              </div>
              <div className="md:px-5">
                <div className="text-xs font-medium text-[var(--ink-muted)]">60+ High-Match %</div>
                <div className="flex items-baseline gap-2 mt-1.5">
                  <div className="text-2xl font-semibold text-[var(--ink)] tabular-nums tracking-tight">
                    {qualityMetric
                      ? qualityMetric.eligible_jobs > 0
                        ? `${qualityMetric.high_match_60_pct.toFixed(1)}%`
                        : "0%"
                      : "—"}
                  </div>
                  {qualityMetric && avgHighMatchPct != null && qualityMetric.eligible_jobs > 0 && (
                    <span
                      className={`font-mono text-[11px] font-medium tabular-nums ${
                        qualityMetric.high_match_60_pct >= avgHighMatchPct
                          ? "text-[var(--status-ok)]"
                          : "text-[var(--ink-muted)]"
                      }`}
                    >
                      {qualityMetric.high_match_60_pct >= avgHighMatchPct ? "+" : ""}
                      {(qualityMetric.high_match_60_pct - avgHighMatchPct).toFixed(1)}% vs avg
                    </span>
                  )}
                </div>
                {qualityMetric && (
                  <>
                    <div className="mt-2 h-1.5 w-full rounded-full bg-[var(--surface-subtle)] overflow-hidden">
                      <div
                        className="h-full rounded-full bg-[var(--signal)] transition-all"
                        style={{
                          width: `${Math.min(100, Math.max(0, qualityMetric.eligible_jobs > 0 ? qualityMetric.high_match_60_pct : 0))}%`,
                        }}
                      />
                    </div>
                    <div className="text-xs text-[var(--ink-muted)] tabular-nums mt-1.5">
                      {qualityMetric.high_match_60_count} / {qualityMetric.eligible_jobs} eligible
                    </div>
                  </>
                )}
              </div>
              <div className="md:px-5">
                <div className="text-xs font-medium text-[var(--ink-muted)]">Eligible / Open Jobs</div>
                <div className="text-2xl font-semibold text-[var(--ink)] tabular-nums tracking-tight mt-1.5">
                  {qualityMetric ? (
                    <>
                      {qualityMetric.eligible_jobs}{" "}
                      <span className="text-base font-normal text-[var(--ink-muted)]">
                        / {qualityMetric.open_jobs}
                      </span>
                    </>
                  ) : (
                    "—"
                  )}
                </div>
                {qualityMetric && (
                  <div className="text-xs text-[var(--ink-muted)] tabular-nums mt-1">
                    {qualityMetric.matching_coverage_pct.toFixed(1)}% scored
                  </div>
                )}
              </div>
              <div className="md:pl-5">
                <div className="text-xs font-medium text-[var(--ink-muted)]">Missing Scores</div>
                <div className="flex items-center gap-2 mt-1.5">
                  <span
                    className={`text-2xl font-semibold tabular-nums tracking-tight ${
                      qualityMetric && qualityMetric.missing_score_count > 0
                        ? "text-[var(--status-warn)]"
                        : "text-[var(--ink)]"
                    }`}
                  >
                    {qualityMetric ? qualityMetric.missing_score_count : "—"}
                  </span>
                  {qualityMetric && qualityMetric.missing_score_count > 0 && (
                    <StatusPill status="pending" label="pending" />
                  )}
                </div>
                {qualityMetric && (
                  <div className="text-xs text-[var(--ink-muted)] tabular-nums mt-1">
                    {qualityMetric.scored_eligible_jobs} scored eligible
                  </div>
                )}
              </div>
              {company.notes && (
                <div className="sm:col-span-2 md:col-span-4 text-xs text-[var(--ink-secondary)] pt-3 mt-1 border-t border-[var(--border)]">
                  Notes: {company.notes}
                </div>
              )}
            </Card>

            {/* Career Sources Management & Contacts (2-col) */}
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
              <Card className="overflow-hidden">
              <CardHeader
                title={`Career sources (${company.sources.length})`}
                description="All monitored career-page endpoints for this company"
                action={
                  isAdmin ? (
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        disabled={discovering}
                        onClick={handleDiscoverSources}
                      >
                        <Compass className={`w-3.5 h-3.5 ${discovering ? "animate-spin" : ""}`} />
                        {discovering ? "Discovering..." : "Discover sources"}
                      </Button>
                      <Button
                        type="button"
                        variant="primary"
                        size="sm"
                        onClick={() => {
                          setSourceErr(null);
                          setShowAddSource((v) => !v);
                        }}
                      >
                        {showAddSource ? <X className="w-3.5 h-3.5" /> : <Plus className="w-3.5 h-3.5" />}
                        {showAddSource ? "Close" : "Add source"}
                      </Button>
                    </div>
                  ) : undefined
                }
              />

              {sourceErr && (
                <StatusBanner tone="danger" className="mx-5 mt-4">
                  {sourceErr}
                </StatusBanner>
              )}

              {discoveryReport !== null && (
                <div className="mx-5 mt-4 p-4 rounded-lg border border-[var(--border)] bg-[var(--surface-subtle)] space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-xs font-semibold text-[var(--ink)]">
                      Discovered candidate sources ({discoveryReport.discovered.length})
                    </div>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={() => setDiscoveryReport(null)}
                    >
                      Dismiss
                    </Button>
                  </div>
                  {discoveryReport.redirect_detected && discoveryReport.final_url && (
                    <div className="text-xs text-[var(--ink-secondary)] rounded border border-[var(--border)] bg-[var(--surface)] px-3 py-2">
                      Redirect detected:{" "}
                      <span className="font-mono">{discoveryReport.redirected_from || company.careers_url}</span>
                      {" -> "}
                      <span className="font-mono font-medium">{discoveryReport.final_url}</span>
                    </div>
                  )}
                  {discoveryReport.discovered.length === 0 ? (
                    <div className="text-xs text-[var(--ink-muted)]">
                      No additional career sources were detected from {company.careers_url}.
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {discoveryReport.discovered.map((cand) => {
                        const alreadyExists = company.sources.some(
                          (s) => s.source_url === cand.source_url
                        );
                        return (
                          <div
                            key={`${cand.source_type}-${cand.source_url}`}
                            className="flex flex-wrap items-center justify-between gap-3 rounded border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs"
                          >
                            <div className="min-w-0 flex-1">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-mono font-semibold text-[var(--ink)]">
                                  {cand.source_type}
                                </span>
                                {cand.portal_category && (
                                  <span className="rounded bg-[var(--surface-subtle)] px-1.5 py-0.5 text-[11px] text-[var(--ink-secondary)]">
                                    {cand.portal_category}
                                  </span>
                                )}
                                <span className="text-[var(--ink-muted)] tabular-nums">
                                  confidence:{" "}
                                  {typeof cand.confidence === "number"
                                    ? `${(cand.confidence * 100).toFixed(0)}%`
                                    : cand.confidence}
                                </span>
                                <span className="text-[var(--ink-muted)]">
                                  via {cand.discovered_from}
                                </span>
                              </div>
                              <div className="font-mono text-[11px] text-[var(--ink-secondary)] truncate mt-0.5">
                                {cand.source_url}
                              </div>
                            </div>
                            {isAdmin && (
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                disabled={alreadyExists || addingDiscoveredUrl === cand.source_url}
                                onClick={() => handleAddDiscoveredSource(cand)}
                              >
                                {alreadyExists
                                  ? "Already added"
                                  : addingDiscoveredUrl === cand.source_url
                                    ? "Adding..."
                                    : "Add source"}
                              </Button>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                  {(discoveryReport.detected_unsupported_ats?.length ?? 0) > 0 && (
                    <div className="text-xs text-[var(--ink-muted)] pt-1">
                      Unsupported ATS detected:{" "}
                      {discoveryReport.detected_unsupported_ats!
                        .map((u) => `${u.source_type} (${u.source_url})`)
                        .join(", ")}
                    </div>
                  )}
                  {(discoveryReport.rejected_sources?.length ?? 0) > 0 && (
                    <details className="text-xs text-[var(--ink-muted)] pt-1">
                      <summary className="cursor-pointer select-none font-medium text-[var(--ink-secondary)]">
                        Filtered out {discoveryReport.rejected_sources!.length} rejected{" "}
                        {discoveryReport.rejected_sources!.length === 1 ? "URL" : "URLs"}
                      </summary>
                      <ul className="mt-1.5 space-y-1 pl-4 list-disc">
                        {discoveryReport.rejected_sources!.map((r, idx) => (
                          <li key={`${r.source_url}-${idx}`} className="font-mono text-[11px]">
                            {r.source_url} — <span className="text-[var(--ink-secondary)]">{r.reason}</span>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>
              )}

              {showAddSource && isAdmin && (
                <form
                  onSubmit={handleAddSource}
                  className="mx-5 mt-4 p-4 rounded-lg border border-[var(--signal-border)] bg-[var(--surface-subtle)]/50 space-y-4"
                >
                  <div className="text-xs font-semibold text-[var(--ink)]">Add new career source</div>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div>
                      <FieldLabel htmlFor="new-src-url">Source URL</FieldLabel>
                      <Input
                        id="new-src-url"
                        required
                        type="url"
                        placeholder="https://..."
                        value={newSourceUrl}
                        onChange={(e) => setNewSourceUrl(e.target.value)}
                      />
                    </div>
                    <div>
                      <FieldLabel htmlFor="new-src-type">Adapter type</FieldLabel>
                      <Select
                        id="new-src-type"
                        value={newSourceType}
                        onChange={(e) => setNewSourceType(e.target.value)}
                      >
                        <option value="">Auto-detect from URL</option>
                        {ADAPTER_OPTIONS.map((opt) => (
                          <option key={opt} value={opt}>
                            {opt}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div>
                      <FieldLabel htmlFor="new-src-interval">
                        Scrape interval (seconds, 30–86400)
                      </FieldLabel>
                      <Input
                        id="new-src-interval"
                        type="number"
                        min={30}
                        max={86400}
                        placeholder="Global default"
                        value={newSourcePollInterval}
                        onChange={(e) => setNewSourcePollInterval(e.target.value)}
                      />
                    </div>
                  </div>
                  <div>
                    <FieldLabel htmlFor="new-src-config">Adapter config JSON</FieldLabel>
                    <Textarea
                      id="new-src-config"
                      rows={3}
                      value={newSourceConfig}
                      onChange={(e) => setNewSourceConfig(e.target.value)}
                      className="font-mono text-xs"
                    />
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <label className="flex items-center gap-2 text-sm text-[var(--ink-secondary)] cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={newSourceEnabled}
                        onChange={(e) => setNewSourceEnabled(e.target.checked)}
                        className="accent-[var(--signal)] w-4 h-4"
                      />
                      Source enabled
                    </label>
                    <div className="flex gap-2">
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => setShowAddSource(false)}
                      >
                        Cancel
                      </Button>
                      <Button type="submit" variant="primary" size="sm" disabled={sourceSaving}>
                        <Save className="w-3.5 h-3.5" />
                        {sourceSaving ? "Adding..." : "Add source"}
                      </Button>
                    </div>
                  </div>
                </form>
              )}

              <div className="p-5">
                {company.sources.length === 0 ? (
                  <EmptyState
                    title="No career sources configured"
                    description="Add a source manually or run Discover sources to detect ATS boards."
                  />
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {company.sources.map((src) => {
                    const effectiveSec = src.effective_interval_seconds ?? null;
                    const baseSec = src.poll_interval_seconds ?? src.base_interval_seconds ?? null;
                    const mult = src.backoff_multiplier ?? 1;
                    const streak = src.unproductive_streak ?? 0;
                    const isSourceActive = Boolean(company.is_enabled && src.is_enabled);
                    const hasError = Boolean(src.last_error) || (src.consecutive_failures ?? 0) > 0;
                    const nextRun = formatNextRunRelative(
                      src.next_run_at,
                      isSourceActive,
                      src.last_attempt_at,
                      nowMs,
                      true
                    );
                    const isEditingThis = editingSourceId === src.id;

                    return (
                      <div
                        key={src.id}
                        className="rounded-lg border border-[var(--border)] p-4 space-y-3 text-sm"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono font-semibold text-[var(--ink)] capitalize">
                                {src.source_type}
                              </span>
                              <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-[var(--surface-subtle)] border border-[var(--border)] font-mono text-[11px] text-[var(--ink-secondary)] tabular-nums">
                                {src.open_jobs_count ?? 0} open roles
                              </span>
                              <StatusPill
                                status={
                                  !company.is_enabled || !src.is_enabled
                                    ? "paused"
                                    : hasError
                                      ? "error"
                                      : "active"
                                }
                                label={
                                  !company.is_enabled
                                    ? "Company paused"
                                    : !src.is_enabled
                                      ? "Paused"
                                      : hasError
                                        ? "Error"
                                        : "Active"
                                }
                              />
                              {mult > 1 ? (
                                <StatusPill
                                  status="running"
                                  label={`${mult}× backoff${streak > 0 ? ` · streak ${streak}` : ""}`}
                                />
                              ) : (
                                <StatusPill
                                  status="default"
                                  label={src.poll_interval_seconds != null ? "custom 1×" : "1× default"}
                                />
                              )}
                            </div>
                            <div
                              className="font-mono text-xs text-[var(--ink-secondary)] truncate mt-1"
                              title={src.source_url}
                            >
                              {src.source_url}
                            </div>
                          </div>

                          {isAdmin && (
                            <div className="flex items-center gap-1.5">
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                onClick={() =>
                                  isEditingThis ? setEditingSourceId(null) : startEditSource(src)
                                }
                              >
                                {isEditingThis ? (
                                  <X className="w-3.5 h-3.5" />
                                ) : (
                                  <Pencil className="w-3.5 h-3.5" />
                                )}
                                {isEditingThis ? "Close" : "Edit"}
                              </Button>
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                onClick={() => handleToggleSourceEnabled(src)}
                                title={src.is_enabled ? "Pause source" : "Resume source"}
                              >
                                {src.is_enabled ? (
                                  <Pause className="w-3.5 h-3.5" />
                                ) : (
                                  <Play className="w-3.5 h-3.5" />
                                )}
                                {src.is_enabled ? "Pause" : "Resume"}
                              </Button>
                              <Button
                                type="button"
                                variant="danger"
                                size="sm"
                                onClick={() => setDeleteSourceTarget(src)}
                                aria-label={`Delete ${src.source_type} source`}
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </Button>
                            </div>
                          )}
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4 pt-3 border-t border-[var(--border)] text-xs">
                          <div>
                            <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--ink-muted)]">
                              Last attempt / success
                            </div>
                            <div className="font-mono text-[var(--ink)] tabular-nums mt-1">
                              {formatIST(src.last_attempt_at)}
                              <span className="mx-1 text-[var(--border-strong)]">/</span>
                              {formatIST(src.last_success_at)}
                            </div>
                          </div>
                          <div>
                            <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--ink-muted)]">
                              Consecutive failures
                            </div>
                            <div className="font-semibold text-[var(--ink)] tabular-nums mt-1">
                              {src.consecutive_failures ?? 0}
                            </div>
                          </div>
                          <div>
                            <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--ink-muted)]">
                              Scrape interval
                            </div>
                            <div className="font-mono text-[var(--ink)] tabular-nums mt-1">
                              {formatIntervalSeconds(effectiveSec)}
                              {effectiveSec != null && (
                                <span className="text-[var(--ink-muted)] ml-1">
                                  ({effectiveSec}s)
                                </span>
                              )}
                            </div>
                            {baseSec != null && effectiveSec != null && effectiveSec !== baseSec && (
                              <div className="text-[11px] text-[var(--ink-muted)] mt-0.5 tabular-nums">
                                Base: {formatIntervalSeconds(baseSec)} ({baseSec}s)
                              </div>
                            )}
                          </div>
                          <div>
                            <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--ink-muted)]">
                              Next run
                            </div>
                            <div className="font-mono text-[var(--ink)] tabular-nums mt-1">
                              {nextRun.primary}
                            </div>
                            {nextRun.secondary && (
                              <div className="font-mono text-[11px] text-[var(--ink-muted)] mt-0.5 tabular-nums">
                                {nextRun.secondary}
                              </div>
                            )}
                          </div>
                        </div>

                        {src.last_error && (
                          <StatusBanner tone="danger" className="text-xs py-2 [overflow-wrap:anywhere]">
                            Last error: {src.last_error}
                          </StatusBanner>
                        )}

                        {isEditingThis && isAdmin && (
                          <form
                            onSubmit={handleSaveSourceEdit}
                            className="pt-3 border-t border-[var(--border)] space-y-3"
                          >
                            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                              <div>
                                <FieldLabel htmlFor={`edit-src-url-${src.id}`}>Source URL</FieldLabel>
                                <Input
                                  id={`edit-src-url-${src.id}`}
                                  required
                                  type="url"
                                  value={editSrcUrl}
                                  onChange={(e) => setEditSrcUrl(e.target.value)}
                                />
                              </div>
                              <div>
                                <FieldLabel htmlFor={`edit-src-type-${src.id}`}>Adapter type</FieldLabel>
                                <Select
                                  id={`edit-src-type-${src.id}`}
                                  value={editSrcType}
                                  onChange={(e) => setEditSrcType(e.target.value)}
                                >
                                  {ADAPTER_OPTIONS.map((opt) => (
                                    <option key={opt} value={opt}>
                                      {opt}
                                    </option>
                                  ))}
                                </Select>
                              </div>
                              <div>
                                <FieldLabel htmlFor={`edit-src-interval-${src.id}`}>
                                  Scrape interval (30–86400s)
                                </FieldLabel>
                                <Input
                                  id={`edit-src-interval-${src.id}`}
                                  type="number"
                                  min={30}
                                  max={86400}
                                  placeholder="Global default"
                                  value={editSrcPollInterval}
                                  onChange={(e) => setEditSrcPollInterval(e.target.value)}
                                />
                              </div>
                            </div>
                            <div>
                              <FieldLabel htmlFor={`edit-src-config-${src.id}`}>
                                Adapter config JSON
                              </FieldLabel>
                              <Textarea
                                id={`edit-src-config-${src.id}`}
                                rows={3}
                                value={editSrcConfig}
                                onChange={(e) => setEditSrcConfig(e.target.value)}
                                className="font-mono text-xs"
                              />
                            </div>
                            <div className="flex flex-wrap items-center justify-between gap-3">
                              <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] cursor-pointer select-none">
                                <input
                                  type="checkbox"
                                  checked={editSrcEnabled}
                                  onChange={(e) => setEditSrcEnabled(e.target.checked)}
                                  className="accent-[var(--signal)] w-4 h-4"
                                />
                                Source enabled
                              </label>
                              <div className="flex gap-2">
                                <Button
                                  type="button"
                                  variant="secondary"
                                  size="sm"
                                  onClick={() => setEditingSourceId(null)}
                                >
                                  Cancel
                                </Button>
                                <Button type="submit" variant="primary" size="sm" disabled={sourceSaving}>
                                  <Save className="w-3.5 h-3.5" />
                                  {sourceSaving ? "Saving..." : "Save source"}
                                </Button>
                              </div>
                            </div>
                          </form>
                        )}
                      </div>
                    );
                  })}
                  </div>
                )}
              </div>
            </Card>

            <CompanyContactsPanel companyId={company.id} companyName={company.name} />
            </div>

            <Card className="overflow-hidden">
              <CardHeader
                title={`Monitoring run history (${runs.length})`}
                description="Recent poll results and job delta counts for this company"
                action={
                  <span className="text-[11px] font-mono text-[var(--ink-muted)] tabular-nums">
                    Sorted by Started IST ↓
                  </span>
                }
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
                  <thead className="bg-[var(--surface-subtle)] text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)] border-b border-[var(--border)]">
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
                        className="text-[11px] uppercase tracking-wider"
                      />
                      <th scope="col" className="px-4 py-3 font-semibold whitespace-nowrap">
                        Source
                      </th>
                      <SortableTh
                        label="Status"
                        direction={sort?.key === "status" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "status"))}
                        className="text-[11px] uppercase tracking-wider"
                      />
                      <SortableTh
                        label="Duration"
                        direction={sort?.key === "duration_ms" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "duration_ms"))}
                        className="text-[11px] uppercase tracking-wider"
                      />
                      <SortableTh
                        label="Discovered"
                        direction={sort?.key === "jobs_discovered" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "jobs_discovered"))}
                        className="text-[11px] uppercase tracking-wider"
                      />
                      <SortableTh
                        label="New / Updated / Closed / Repost"
                        direction={sort?.key === "jobs_inserted" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "jobs_inserted"))}
                        className="text-[11px] uppercase tracking-wider"
                      />
                      <SortableTh
                        label="Error"
                        direction={sort?.key === "error_message" ? sort.direction : null}
                        onSort={() => setSort((s) => toggleSort(s, "error_message"))}
                        className="text-[11px] uppercase tracking-wider"
                      />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {runs.length === 0 ? (
                      <tr>
                        <td colSpan={8}>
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
                            <td className="px-4 py-3 font-mono text-xs text-[var(--ink-secondary)] whitespace-nowrap">
                              {r.source_type || "—"}
                            </td>
                            <td className="px-4 py-3">
                              <StatusPill status={r.status} />
                            </td>
                            <td className="px-4 py-3 font-mono text-xs text-[var(--ink-secondary)] tabular-nums whitespace-nowrap">
                              {r.duration_ms != null ? `${(r.duration_ms / 1000).toFixed(1)}s` : "—"}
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

      <ConfirmDialog
        open={Boolean(deleteSourceTarget)}
        onClose={() => setDeleteSourceTarget(null)}
        onConfirm={handleConfirmDeleteSource}
        title={`Delete ${deleteSourceTarget?.source_type || "career"} source?`}
        description={`This permanently removes ${deleteSourceTarget?.source_url || "this source"} from ${company?.name || "this company"}.`}
        confirmLabel="Delete source"
        tone="danger"
        busy={deletingSource}
      />
    </AppShell>
  );
}
