"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowUpRight,
  Download,
  ExternalLink,
  FilePlus2,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import { ScoreBadge } from "@/components/ui/ScoreBadge";
import { ConfirmDialog, ErrorDetailButton, SegmentedTabs } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  Input,
  Select,
  Skeleton,
  StatusBanner,
  buttonClasses,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { forgeApi } from "@/lib/forge-api";
import type { ApplicationStatus, RunListItem, RunListSummary } from "@/lib/forge-types";
import { formatIST } from "@/lib/format";
import type { JobListItem } from "@/lib/types";

const STATUSES: ApplicationStatus[] = ["Saved", "Applied", "Interview", "Offer", "Rejected"];

function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const ms = new Date(iso).getTime();
  if (Number.isNaN(ms)) return "";
  const diffMin = Math.floor((Date.now() - ms) / 60000);
  if (diffMin < 1) return "just now";
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  return `${diffDay}d ago`;
}

function HistoryInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeTab: "history" | "ready" =
    searchParams.get("tab") === "ready" ? "ready" : "history";
  const statusFilter = searchParams.get("status") ?? "";
  const runStatusFilter = searchParams.get("run_status") ?? "";
  const onlyHighMatch = searchParams.get("min_score") === "65";
  const queryFilter = searchParams.get("q") ?? "";

  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [summary, setSummary] = useState<RunListSummary>({
    total_runs: 0,
    completed_count: 0,
    running_count: 0,
    failed_count: 0,
    pdf_ready_count: 0,
    applied_count: 0,
    pending_65_jobs_count: 0,
  });
  const [readyJobs, setReadyJobs] = useState<JobListItem[]>([]);
  const [searchInput, setSearchInput] = useState(queryFilter);
  const [loading, setLoading] = useState(true);
  const [confirmDeleteRun, setConfirmDeleteRun] = useState<RunListItem | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const [tailoringJobId, setTailoringJobId] = useState<number | null>(null);
  const [batchQueueing, setBatchQueueing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const updateURL = useCallback(
    (next: {
      tab?: string;
      status?: string;
      run_status?: string;
      min_score?: string;
      q?: string;
    }) => {
      const sp = new URLSearchParams();
      const t = next.tab ?? activeTab;
      const s = next.status ?? statusFilter;
      const rs = next.run_status ?? runStatusFilter;
      const ms = next.min_score ?? (onlyHighMatch ? "65" : "");
      const q = next.q ?? queryFilter;
      if (t === "ready") sp.set("tab", "ready");
      if (s) sp.set("status", s);
      if (rs) sp.set("run_status", rs);
      if (ms) sp.set("min_score", ms);
      if (q) sp.set("q", q);
      const qs = sp.toString();
      router.replace(`/tailor/history${qs ? `?${qs}` : ""}`, { scroll: false });
    },
    [activeTab, statusFilter, runStatusFilter, onlyHighMatch, queryFilter, router]
  );

  // Debounced live search
  useEffect(() => {
    const trimmed = searchInput.trim();
    if (trimmed === queryFilter) return;
    const timer = window.setTimeout(() => {
      updateURL({ q: trimmed });
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput, queryFilter, updateURL]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [runsRes, readyRes] = await Promise.all([
        forgeApi.listRunsWithSummary({
          status: statusFilter || undefined,
          run_status: runStatusFilter || undefined,
          min_match_score: onlyHighMatch ? 65 : undefined,
          q: queryFilter || undefined,
        }),
        apiFetch<{ total: number; items: JobListItem[] }>(
          `/api/v1/jobs?status=open&location_eligibility=eligible&min_score=65&tailored=untailored&sort_by=score&sort_dir=desc&limit=50${
            queryFilter ? `&q=${encodeURIComponent(queryFilter)}` : ""
          }`
        ).catch(() => ({ total: 0, items: [] as JobListItem[] })),
      ]);
      setRuns(runsRes.runs);
      setSummary(runsRes.summary);
      setReadyJobs(readyRes.items ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tailoring runs");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, runStatusFilter, onlyHighMatch, queryFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (summary.running_count === 0) return;
    const timer = setInterval(() => {
      void loadAll();
    }, 5000);
    return () => clearInterval(timer);
  }, [summary.running_count, loadAll]);

  async function handleStatusChange(runId: string, nextStatus: ApplicationStatus) {
    try {
      await forgeApi.updateRunStatus(runId, nextStatus);
      setRuns((prev) => prev.map((r) => (r.run_id === runId ? { ...r, status: nextStatus } : r)));
      toast.success(`Updated application stage to ${nextStatus}.`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to update status");
    }
  }

  async function handleConfirmDelete() {
    if (!confirmDeleteRun) return;
    const targetId = confirmDeleteRun.run_id;
    setDeletingId(targetId);
    try {
      await forgeApi.deleteRun(targetId);
      setRuns((prev) => prev.filter((r) => r.run_id !== targetId));
      setConfirmDeleteRun(null);
      toast.success("Tailoring run deleted.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to delete run");
    } finally {
      setDeletingId(null);
    }
  }

  async function handleRetry(runId: string) {
    setRetryingId(runId);
    try {
      const started = await forgeApi.retryRun(runId);
      router.push(`/tailor/runs/${encodeURIComponent(started.run_id)}/thinking`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Retry failed");
    } finally {
      setRetryingId(null);
    }
  }

  async function handleTailorSingleJob(jobId: number) {
    setTailoringJobId(jobId);
    try {
      const started = await forgeApi.startRun({
        job_posting_id: jobId,
        raw_jd: "",
        use_mock: false,
      });
      router.push(`/tailor/runs/${encodeURIComponent(started.run_id)}/thinking`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to start tailoring for job");
    } finally {
      setTailoringJobId(null);
    }
  }

  async function handleBatchTailor(limit = 5) {
    setBatchQueueing(true);
    try {
      const res = await forgeApi.tailorMatchedJobs({ limit, min_score: 65 });
      toast.success(
        res.count > 0
          ? `Queued ${res.count} matched ≥ 65% job(s) for background resume tailoring.`
          : "No eligible untailored ≥ 65% jobs to queue."
      );
      await loadAll();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Batch tailoring failed");
    } finally {
      setBatchQueueing(false);
    }
  }

  return (
    <AppShell
      title="Tailored runs"
      subtitle="Track 65%+ matched jobs, live tailoring runs, clean PDF exports, and application stages"
      actions={
        <>
          <Button variant="secondary" size="sm" onClick={() => void loadAll()} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Link href="/tailor/new" className={buttonClasses("primary", "sm")}>
            <FilePlus2 className="w-3.5 h-3.5" />
            New tailoring
          </Link>
        </>
      }
    >
      {error && (
        <StatusBanner tone="danger" className="mb-4">
          {error}
        </StatusBanner>
      )}

      {/* Top KPI Strip (clickable filter shortcuts) */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 mb-5">
        <button
          type="button"
          onClick={() => updateURL({ tab: "ready" })}
          className={`text-left rounded-[var(--radius-lg)] border p-4 transition-colors cursor-pointer ${
            activeTab === "ready"
              ? "border-[var(--signal-border)] bg-[var(--signal-soft)]/50"
              : "border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-subtle)]/70"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ink-muted)]">Ready ≥ 65%</span>
            <Sparkles className="w-3.5 h-3.5 text-[var(--signal)] shrink-0" aria-hidden="true" />
          </div>
          <div className="text-2xl font-semibold text-[var(--signal)] tabular-nums mt-1.5">
            {summary.pending_65_jobs_count}
          </div>
        </button>
        <button
          type="button"
          onClick={() =>
            updateURL({
              tab: "history",
              run_status: runStatusFilter === "running" ? "" : "running",
              status: "",
            })
          }
          className={`text-left rounded-[var(--radius-lg)] border p-4 transition-colors cursor-pointer ${
            activeTab === "history" && runStatusFilter === "running"
              ? "border-[var(--signal-border)] bg-[var(--signal-soft)]/40"
              : "border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-subtle)]/70"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ink-muted)]">Running</span>
            <RefreshCw className={`w-3.5 h-3.5 text-[var(--ink-muted)] shrink-0 ${summary.running_count > 0 ? "animate-spin text-[var(--signal)]" : ""}`} aria-hidden="true" />
          </div>
          <div className="text-2xl font-semibold text-[var(--ink)] tabular-nums mt-1.5">
            {summary.running_count}
          </div>
        </button>
        <button
          type="button"
          onClick={() =>
            updateURL({
              tab: "history",
              run_status: runStatusFilter === "completed" ? "" : "completed",
              status: "",
            })
          }
          className={`text-left rounded-[var(--radius-lg)] border p-4 transition-colors cursor-pointer ${
            activeTab === "history" && runStatusFilter === "completed"
              ? "border-[var(--status-ok-border)] bg-[var(--status-ok-bg)]/50"
              : "border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-subtle)]/70"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ink-muted)]">PDF Ready</span>
            <Download className="w-3.5 h-3.5 text-[var(--status-ok)] shrink-0" aria-hidden="true" />
          </div>
          <div className="text-2xl font-semibold text-[var(--status-ok)] tabular-nums mt-1.5">
            {summary.pdf_ready_count}
          </div>
        </button>
        <button
          type="button"
          onClick={() =>
            updateURL({
              tab: "history",
              status: statusFilter === "Applied" ? "" : "Applied",
              run_status: "",
            })
          }
          className={`text-left rounded-[var(--radius-lg)] border p-4 transition-colors cursor-pointer ${
            activeTab === "history" && statusFilter === "Applied"
              ? "border-[var(--signal-border)] bg-[var(--signal-soft)]/40"
              : "border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-subtle)]/70"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ink-muted)]">Applied</span>
            <ExternalLink className="w-3.5 h-3.5 text-[var(--ink-muted)] shrink-0" aria-hidden="true" />
          </div>
          <div className="text-2xl font-semibold text-[var(--ink)] tabular-nums mt-1.5">
            {summary.applied_count}
          </div>
        </button>
        <button
          type="button"
          onClick={() =>
            updateURL({
              tab: "history",
              run_status: runStatusFilter === "failed" ? "" : "failed",
              status: "",
            })
          }
          className={`text-left rounded-[var(--radius-lg)] border p-4 col-span-2 sm:col-span-1 transition-colors cursor-pointer ${
            activeTab === "history" && runStatusFilter === "failed"
              ? "border-[var(--status-danger-border)] bg-[var(--status-danger-bg)]/50"
              : "border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-subtle)]/70"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ink-muted)]">Failed</span>
            <X className="w-3.5 h-3.5 text-[var(--status-danger)] shrink-0" aria-hidden="true" />
          </div>
          <div className="text-2xl font-semibold text-[var(--status-danger)] tabular-nums mt-1.5">
            {summary.failed_count}
          </div>
        </button>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <SegmentedTabs
          ariaLabel="Tailoring history views"
          value={activeTab}
          onChange={(tab) => updateURL({ tab })}
          options={[
            { value: "history", label: `Tailored Resumes History (${runs.length})` },
            { value: "ready", label: `Ready to Tailor ≥ 65% (${readyJobs.length})` },
          ]}
        />

        {activeTab === "ready" && readyJobs.length > 0 && (
          <Button
            variant="primary"
            size="sm"
            disabled={batchQueueing}
            onClick={() => void handleBatchTailor(5)}
          >
            <Sparkles className="w-3.5 h-3.5" />
            {batchQueueing ? "Queuing..." : "Tailor top 5 matched jobs"}
          </Button>
        )}
      </div>

      {/* Filter Bar */}
      <Card className="mb-5 p-3.5">
        <div className="flex flex-col sm:flex-row sm:items-center gap-2.5">
          <div className="relative flex-1 min-w-0">
            <Search
              className="w-4 h-4 text-[var(--ink-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <Input
              aria-label="Search tailoring runs"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search company, role, or run ID..."
              className="pl-9 pr-8 h-[38px]"
            />
            {searchInput && (
              <button
                type="button"
                onClick={() => setSearchInput("")}
                aria-label="Clear search"
                className="absolute right-2 top-1/2 -translate-y-1/2 w-6 h-6 rounded flex items-center justify-center text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-[var(--surface-subtle)] cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          {activeTab === "history" && (
            <div className="flex flex-wrap sm:flex-nowrap items-center gap-2 shrink-0">
              <Select
                aria-label="Filter by application stage"
                value={statusFilter}
                onChange={(e) => updateURL({ status: e.target.value })}
                className="w-full sm:w-[152px] h-[38px] text-xs"
              >
                <option value="">All app stages</option>
                {STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </Select>
              <Select
                aria-label="Filter by run state"
                value={runStatusFilter}
                onChange={(e) => updateURL({ run_status: e.target.value })}
                className="w-full sm:w-[144px] h-[38px] text-xs"
              >
                <option value="">All run states</option>
                <option value="completed">Completed</option>
                <option value="running">Running</option>
                <option value="failed">Failed</option>
              </Select>
              <button
                type="button"
                onClick={() => updateURL({ min_score: onlyHighMatch ? "" : "65" })}
                aria-pressed={onlyHighMatch}
                className={`h-[38px] px-3 rounded-[var(--radius-md)] border text-xs font-medium shrink-0 cursor-pointer transition-colors ${
                  onlyHighMatch
                    ? "bg-[var(--signal-soft)] text-[var(--signal)] border-[var(--signal-border)]"
                    : "bg-[var(--surface)] text-[var(--ink-secondary)] border-[var(--border-strong)] hover:bg-[var(--surface-subtle)]"
                }`}
              >
                ≥ 65%
              </button>
              {(statusFilter || runStatusFilter || onlyHighMatch || searchInput) && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setSearchInput("");
                    updateURL({ q: "", status: "", run_status: "", min_score: "" });
                  }}
                >
                  Reset
                </Button>
              )}
            </div>
          )}
        </div>
      </Card>

      {activeTab === "ready" ? (
        <Card>
          <CardHeader
            title={`Scraped jobs ≥ 65% ready to tailor (${readyJobs.length})`}
            description="Open, location-eligible scraped jobs scoring ≥ 65% without a completed or running tailored resume"
          />
          <div className="px-5">
            {loading && readyJobs.length === 0 ? (
              <div className="space-y-3 py-5">
                {Array.from({ length: 4 }).map((_, i) => (
                  <Skeleton key={i} className="h-14 w-full" />
                ))}
              </div>
            ) : readyJobs.length === 0 ? (
              <div className="py-5">
                <EmptyState
                  title="All ≥ 65% matched jobs are tailored"
                  description="When InfraHireJobs scrapes new eligible roles scoring ≥ 65%, they will appear here ready for 1-click tailoring."
                  action={
                    <Link href="/jobs" className={buttonClasses("secondary", "sm")}>
                      Browse all jobs
                    </Link>
                  }
                />
              </div>
            ) : (
              <div className="divide-y divide-[var(--border)]">
                {readyJobs.map((job) => (
                  <div
                    key={job.id}
                    className="py-3.5 -mx-5 px-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 hover:bg-[var(--surface-subtle)]/50 transition-colors"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 min-w-0">
                        <ScoreBadge score={job.latest_score} />
                        <Link
                          href={`/jobs/${job.id}`}
                          className="font-semibold text-sm text-[var(--ink)] hover:text-[var(--signal)] inline-flex items-center gap-1 min-w-0"
                          title={job.title}
                        >
                          <span className="truncate">{job.title}</span>
                          <ArrowUpRight className="w-3.5 h-3.5 shrink-0 text-[var(--ink-muted)]" />
                        </Link>
                      </div>
                      <div className="text-xs text-[var(--ink-muted)] mt-1 truncate">
                        <span className="font-medium text-[var(--ink-secondary)]">
                          {job.company_name}
                        </span>
                        {" · "}
                        {(job.locations || []).join(", ") || "Location unknown"}
                        {" · "}
                        {job.work_mode}
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <Link
                        href={`/tailor/new?jobId=${job.id}`}
                        className={buttonClasses("secondary", "sm")}
                      >
                        Review &amp; Loop B
                      </Link>
                      <Button
                        variant="primary"
                        size="sm"
                        disabled={tailoringJobId === job.id}
                        onClick={() => void handleTailorSingleJob(job.id)}
                      >
                        <Play className="w-3.5 h-3.5" />
                        {tailoringJobId === job.id ? "Starting..." : "Tailor now"}
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 px-1">
            <h2 className="text-sm font-semibold text-[var(--ink)] tabular-nums">
              Saved runs ({runs.length})
            </h2>
            <span className="text-xs text-[var(--ink-muted)]">
              Click any run to open the LaTeX workbench, download clean PDFs, or retry failed runs
            </span>
          </div>
          {loading && runs.length === 0 ? (
            <div className="space-y-3">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-20 w-full rounded-[var(--radius-lg)]" />
              ))}
            </div>
          ) : runs.length === 0 ? (
            <Card className="p-5">
              <EmptyState
                title="No tailoring runs match your filter"
                description="Start a new tailoring run from a ≥ 65% scraped job or paste a job description."
                action={
                  <Link href="/tailor/new" className={buttonClasses("primary", "sm")}>
                    New tailoring
                  </Link>
                }
              />
            </Card>
          ) : (
            <div className="space-y-3">
              {runs.map((r) => (
                <Card
                  key={r.run_id}
                  className="p-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3 hover:shadow-[var(--shadow-elevated)] transition-shadow"
                >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 min-w-0">
                        {r.job_match_score != null && <ScoreBadge score={r.job_match_score} />}
                        <Link
                          href={
                            r.run_status === "running"
                              ? `/tailor/runs/${encodeURIComponent(r.run_id)}/thinking`
                              : `/tailor/runs/${encodeURIComponent(r.run_id)}`
                          }
                          className="font-semibold text-sm text-[var(--ink)] hover:text-[var(--signal)] inline-flex items-center gap-1 min-w-0"
                          title={r.title || "Untitled role"}
                        >
                          <span className="truncate">{r.title || "Untitled role"}</span>
                          <ArrowUpRight className="w-3.5 h-3.5 shrink-0 text-[var(--ink-muted)]" />
                        </Link>
                        {r.run_status === "running" && (
                          <span className="text-[11px] px-2 py-0.5 rounded-full bg-[var(--status-info-bg)] text-[var(--status-info)] border border-[var(--status-info-border)] font-medium whitespace-nowrap shrink-0">
                            Stage {r.current_stage ?? 1}/4
                          </span>
                        )}
                        {r.run_status === "completed" && (
                          <span className="text-[11px] px-2 py-0.5 rounded-full bg-[var(--status-ok-bg)] text-[var(--status-ok)] border border-[var(--status-ok-border)] font-medium whitespace-nowrap shrink-0">
                            Stage 4/4
                          </span>
                        )}
                        {r.run_status === "failed" && (
                          <span className="text-[11px] px-2 py-0.5 rounded-full bg-[var(--status-danger-bg)] text-[var(--status-danger)] border border-[var(--status-danger-border)] font-medium whitespace-nowrap shrink-0">
                            Failed
                          </span>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-xs text-[var(--ink-muted)] mt-1 tabular-nums">
                        <span className="font-medium text-[var(--ink-secondary)]">
                          {r.company}
                        </span>
                        <span aria-hidden="true">·</span>
                        <span className="font-mono text-[11px] text-[var(--ink-tertiary)]">
                          {r.run_id.slice(0, 8)}
                        </span>
                        <span aria-hidden="true">·</span>
                        <span title={formatIST(r.submitted_at)}>
                          {formatIST(r.submitted_at)}
                          {formatRelativeTime(r.submitted_at) ? ` (${formatRelativeTime(r.submitted_at)})` : ""}
                        </span>
                        {r.job_posting_id && (
                          <>
                            <span aria-hidden="true">·</span>
                            <Link
                              href={`/jobs/${r.job_posting_id}`}
                              className="text-[var(--signal)] hover:underline font-medium"
                            >
                              Job #{r.job_posting_id}
                            </Link>
                          </>
                        )}
                        <span aria-hidden="true">·</span>
                        <span>{r.trigger_source === "auto_65" ? "Auto ≥ 65%" : "Manual"}</span>
                        <span aria-hidden="true">·</span>
                        <span>
                          {r.passes_used} {r.passes_used === 1 ? "pass" : "passes"}
                        </span>
                        {r.pdf_page_count ? (
                          <>
                            <span aria-hidden="true">·</span>
                            <span>{r.pdf_page_count}p PDF</span>
                          </>
                        ) : null}
                      </div>

                      {r.run_status === "completed" && (
                        <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-mono tabular-nums mt-2">
                          <span className="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink-secondary)]">
                            Cov {r.coverage.toFixed(1)}%
                          </span>
                          <span className="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink-secondary)]">
                            Qual {r.quality.toFixed(0)}/100
                          </span>
                          <span
                            title={r.factual_status}
                            className={`px-2 py-0.5 rounded-[var(--radius-sm)] border font-semibold ${
                              r.factual_status === "PASS"
                                ? "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border-[var(--status-ok-border)]"
                                : "bg-[var(--status-warn-bg)] text-[var(--status-warn)] border-[var(--status-warn-border)]"
                            }`}
                          >
                            {r.factual_status === "REVIEW_REQUIRED" ? "Review" : r.factual_status}
                          </span>
                        </div>
                      )}

                      {r.run_status === "failed" && r.error_message && (
                        <div className="mt-1">
                          <ErrorDetailButton
                            error={r.error_message}
                            title={`Run error — ${r.title || r.run_id}`}
                          />
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap lg:flex-nowrap items-center gap-2 shrink-0">
                      <div className="flex items-center gap-1.5 shrink-0">
                        {r.pdf_ready && (
                          <a
                            href={forgeApi.pdfUrl(r.run_id, "clean")}
                            target="_blank"
                            rel="noreferrer"
                            className={buttonClasses("secondary", "sm")}
                            title="Download Clean PDF"
                          >
                            <Download className="w-3.5 h-3.5" />
                            Clean PDF
                          </a>
                        )}

                        {r.run_status === "failed" && r.job_posting_id && (
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={retryingId === r.run_id}
                            onClick={() => void handleRetry(r.run_id)}
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                            {retryingId === r.run_id ? "Retrying..." : "Retry"}
                          </Button>
                        )}

                        {r.apply_url && (
                          <a
                            href={r.apply_url}
                            target="_blank"
                            rel="noreferrer"
                            className={buttonClasses("ghost", "sm")}
                            title="Open Apply URL"
                            aria-label={`Open apply URL for ${r.title || r.run_id}`}
                          >
                            Apply
                            <ExternalLink className="w-3.5 h-3.5" />
                          </a>
                        )}

                        <Select
                          aria-label={`Application status for ${r.company}`}
                          value={r.status}
                          onChange={(e) =>
                            handleStatusChange(r.run_id, e.target.value as ApplicationStatus)
                          }
                          className="w-[112px] h-[34px] py-1 px-2.5 text-xs"
                        >
                          {STATUSES.map((s) => (
                            <option key={s} value={s}>
                              {s}
                            </option>
                          ))}
                        </Select>

                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={deletingId === r.run_id}
                          onClick={() => setConfirmDeleteRun(r)}
                          aria-label={`Delete run ${r.run_id}`}
                          className="px-2"
                        >
                          <Trash2 className="w-3.5 h-3.5 text-[var(--status-danger)]" />
                        </Button>
                      </div>
                    </div>
                  </Card>
                ))}
              </div>
          )}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(confirmDeleteRun)}
        onClose={() => setConfirmDeleteRun(null)}
        onConfirm={handleConfirmDelete}
        title={`Delete tailoring run "${confirmDeleteRun?.title || confirmDeleteRun?.run_id || ""}"?`}
        description="This permanently deletes the tailored LaTeX, compiled PDFs, and Git history for this run."
        confirmLabel="Delete run"
        tone="danger"
        busy={Boolean(deletingId)}
      />
    </AppShell>
  );
}

export default function TailorHistoryPage() {
  return (
    <Suspense fallback={null}>
      <HistoryInner />
    </Suspense>
  );
}
