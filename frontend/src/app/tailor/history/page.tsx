"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowUpRight, FilePlus2, Search, Trash2 } from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  Input,
  Select,
  StatusBanner,
  buttonClasses,
} from "@/components/ui/primitives";
import { forgeApi } from "@/lib/forge-api";
import type { ApplicationStatus, RunListItem } from "@/lib/forge-types";
import { formatIST } from "@/lib/format";

const STATUSES: ApplicationStatus[] = ["Saved", "Applied", "Interview", "Offer", "Rejected"];

function HistoryInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const statusFilter = searchParams.get("status") ?? "";
  const queryFilter = searchParams.get("q") ?? "";

  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [searchInput, setSearchInput] = useState(queryFilter);
  const [loading, setLoading] = useState(true);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadRuns = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await forgeApi.listRuns({
        status: statusFilter || undefined,
        q: queryFilter || undefined,
      });
      setRuns(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tailoring runs");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, queryFilter]);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);

  function updateURLFilter(nextStatus: string, nextQ: string) {
    const sp = new URLSearchParams();
    if (nextStatus) sp.set("status", nextStatus);
    if (nextQ) sp.set("q", nextQ);
    const qs = sp.toString();
    router.replace(`/tailor/history${qs ? `?${qs}` : ""}`);
  }

  async function handleStatusChange(runId: string, nextStatus: ApplicationStatus) {
    setError(null);
    try {
      await forgeApi.updateRunStatus(runId, nextStatus);
      setRuns((prev) => prev.map((r) => (r.run_id === runId ? { ...r, status: nextStatus } : r)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status");
    }
  }

  async function handleDelete(runId: string) {
    setDeletingId(runId);
    setError(null);
    try {
      await forgeApi.deleteRun(runId);
      setRuns((prev) => prev.filter((r) => r.run_id !== runId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete run");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <AppShell
      title="Tailored runs"
      subtitle="Track every tailored resume run, live 3-score snapshots, application stage, and LaTeX/PDF exports"
      actions={
        <Link href="/tailor/new" className={buttonClasses("primary", "sm")}>
          <FilePlus2 className="w-3.5 h-3.5" />
          New tailoring
        </Link>
      }
    >
      {error && (
        <StatusBanner tone="danger" className="mb-4">
          {error}
        </StatusBanner>
      )}

      <Card className="mb-5 p-4">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <form
            className="sm:col-span-2 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              updateURLFilter(statusFilter, searchInput.trim());
            }}
          >
            <Input
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search company, role, or run ID..."
            />
            <Button type="submit" variant="secondary" size="sm">
              <Search className="w-3.5 h-3.5" />
              Search
            </Button>
          </form>
          <Select
            value={statusFilter}
            onChange={(e) => updateURLFilter(e.target.value, queryFilter)}
          >
            <option value="">All statuses</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </Select>
        </div>
      </Card>

      <Card>
        <CardHeader
          title={`Saved runs (${runs.length})`}
          description={loading ? "Loading..." : "Click any run to open the split workbench"}
        />
        <div className="p-5">
          {!loading && runs.length === 0 ? (
            <EmptyState
              title="No tailoring runs match your filter"
              description="Start a new tailoring run from a monitored job or paste a job description."
              action={
                <Link href="/tailor/new" className={buttonClasses("primary", "sm")}>
                  New tailoring
                </Link>
              }
            />
          ) : (
            <div className="divide-y divide-[var(--border)]">
              {runs.map((r) => (
                <div
                  key={r.run_id}
                  className="py-3.5 flex flex-wrap items-center justify-between gap-4"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        href={
                          r.run_status === "running"
                            ? `/tailor/runs/${encodeURIComponent(r.run_id)}/thinking`
                            : `/tailor/runs/${encodeURIComponent(r.run_id)}`
                        }
                        className="font-semibold text-sm text-[var(--ink)] hover:text-[var(--signal)] inline-flex items-center gap-1"
                      >
                        <span>{r.title || "Untitled role"}</span>
                        <ArrowUpRight className="w-3.5 h-3.5" />
                      </Link>
                      {r.job_posting_id && (
                        <Link
                          href={`/jobs/${r.job_posting_id}`}
                          className="text-[11px] px-2 py-0.5 rounded bg-[var(--signal-soft)] text-[var(--signal)] border border-[var(--signal-border)] hover:underline"
                        >
                          Job #{r.job_posting_id}
                        </Link>
                      )}
                    </div>
                    <div className="text-xs text-[var(--ink-muted)] mt-0.5">
                      {r.company} • {formatIST(r.submitted_at)} • {r.passes_used} pass(es)
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2.5">
                    <div className="flex items-center gap-1.5 text-xs font-mono tabular-nums">
                      <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)]">
                        Cov {r.coverage.toFixed(1)}%
                      </span>
                      <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)]">
                        Qual {r.quality.toFixed(0)}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded border font-semibold ${
                          r.factual_status === "PASS"
                            ? "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border-[var(--status-ok-border)]"
                            : "bg-[var(--status-warn-bg)] text-[var(--status-warn)] border-[var(--status-warn-border)]"
                        }`}
                      >
                        {r.factual_status}
                      </span>
                    </div>

                    <Select
                      aria-label={`Application status for ${r.company}`}
                      value={r.status}
                      onChange={(e) =>
                        handleStatusChange(r.run_id, e.target.value as ApplicationStatus)
                      }
                      className="w-32 text-xs py-1"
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
                      onClick={() => handleDelete(r.run_id)}
                      aria-label={`Delete run ${r.run_id}`}
                    >
                      <Trash2 className="w-3.5 h-3.5 text-[var(--status-danger)]" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </Card>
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
