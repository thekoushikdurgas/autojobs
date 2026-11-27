"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  CheckCircle2,
  FileCode2,
  FilePlus2,
  FolderKanban,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import {
  Card,
  CardHeader,
  EmptyState,
  StatusBanner,
  buttonClasses,
} from "@/components/ui/primitives";
import { forgeApi } from "@/lib/forge-api";
import type {
  ForgeHealthResponse,
  RunListItem,
  VerifiedCareerProfile,
} from "@/lib/forge-types";
import { formatIST } from "@/lib/format";

export default function TailorDashboardPage() {
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [profiles, setProfiles] = useState<VerifiedCareerProfile[]>([]);
  const [health, setHealth] = useState<ForgeHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([forgeApi.listRuns(), forgeApi.listProfiles(), forgeApi.health().catch(() => null)])
      .then(([rList, pList, h]) => {
        setRuns(rList);
        setProfiles(pList);
        setHealth(h);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const totalRuns = runs.length;
  const avgCoverage =
    totalRuns > 0 ? runs.reduce((acc, r) => acc + r.coverage, 0) / totalRuns : 0;
  const avgQuality =
    totalRuns > 0 ? runs.reduce((acc, r) => acc + r.quality, 0) / totalRuns : 0;
  const verifiedBullets = profiles.reduce((acc, p) => {
    const workCount = (p.work ?? []).reduce(
      (wa, w) => wa + (w.bullets ?? []).filter((b) => b.verified).length,
      0
    );
    const projCount = (p.projects ?? []).reduce(
      (pa, pr) => pa + (pr.bullets ?? []).filter((b) => b.verified).length,
      0
    );
    return acc + workCount + projCount;
  }, 0);

  return (
    <AppShell
      title="Resume Forge"
      subtitle="Ground every tailored resume bullet to verified career history with live 3-score validation and LaTeX export"
      actions={
        <>
          <Link href="/tailor/profiles" className={buttonClasses("secondary", "sm")}>
            <Upload className="w-3.5 h-3.5" />
            Verified profiles
          </Link>
          <Link href="/tailor/new" className={buttonClasses("primary", "sm")}>
            <FilePlus2 className="w-3.5 h-3.5" />
            New tailoring
          </Link>
        </>
      }
    >
      {error && (
        <StatusBanner tone="danger" className="mb-5">
          {error}
        </StatusBanner>
      )}

      {/* Grounding Policy & Quick Start */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        <Card className="lg:col-span-2 p-6 flex flex-col justify-between gap-4">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 text-xs font-semibold text-[var(--signal)] uppercase tracking-wider">
              <FileCode2 className="w-4 h-4" />
              Controlled Tailoring Pipeline
            </div>
            <h2 className="text-xl font-semibold text-[var(--ink)]">
              Tailor. Verify. Export cleanly.
            </h2>
            <p className="text-sm text-[var(--ink-secondary)] max-w-[65ch]">
              Analyze any scraped AutoJobs listing or pasted job description, clarify real
              unstated experience through Loop B, and edit in an Overleaf-style LaTeX workbench
              with per-run Git revision history.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Link href="/tailor/new" className={buttonClasses("primary", "sm")}>
              <FilePlus2 className="w-3.5 h-3.5" />
              Start new tailoring
            </Link>
            <Link href="/jobs" className={buttonClasses("secondary", "sm")}>
              Pick from monitored jobs
            </Link>
            <Link href="/tailor/history" className={buttonClasses("secondary", "sm")}>
              <FolderKanban className="w-3.5 h-3.5" />
              View all runs
            </Link>
          </div>
        </Card>

        <Card className="p-5 bg-[var(--surface-subtle)]/60 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-[var(--ink)]">
            <CheckCircle2 className="w-4 h-4 text-[var(--status-ok)]" />
            Grounding policy active
          </div>
          <ul className="text-xs text-[var(--ink-secondary)] space-y-1.5 list-disc pl-4">
            <li>Zero fabricated metrics, titles, or unverified skills</li>
            <li>Bounded Loop A refinement (max 2 passes)</li>
            <li>Review diff highlights (#FCF55F / #93C572) separated from Clean PDF</li>
          </ul>
          <div className="pt-2 border-t border-[var(--border)] text-xs text-[var(--ink-muted)] space-y-1 font-mono">
            <div>Model: {health?.default_model || "unconfigured"}</div>
            <div>LaTeX: {health?.latex_compiler || "preview-only (no local TeX)"}</div>
          </div>
        </Card>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <Card className="p-4">
          <div className="text-xs font-medium text-[var(--ink-muted)]">Tailoring runs</div>
          <div className="text-2xl font-bold text-[var(--ink)] mt-1 tabular-nums">
            {loading ? "--" : totalRuns}
          </div>
          <div className="text-xs text-[var(--ink-muted)] mt-1">Tracked applications</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs font-medium text-[var(--ink-muted)]">Avg requirement coverage</div>
          <div className="text-2xl font-bold text-[var(--signal)] mt-1 tabular-nums">
            {loading ? "--" : `${avgCoverage.toFixed(1)}%`}
          </div>
          <div className="text-xs text-[var(--ink-muted)] mt-1">Deterministic JD alignment</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs font-medium text-[var(--ink-muted)]">Avg resume quality</div>
          <div className="text-2xl font-bold text-[var(--ink)] mt-1 tabular-nums">
            {loading ? "--" : avgQuality.toFixed(1)}
          </div>
          <div className="text-xs text-[var(--ink-muted)] mt-1">Writing &amp; specificity score</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs font-medium text-[var(--ink-muted)]">Verified bullets</div>
          <div className="text-2xl font-bold text-[var(--ink)] mt-1 tabular-nums">
            {loading ? "--" : verifiedBullets}
          </div>
          <div className="text-xs text-[var(--ink-muted)] mt-1">
            Across {profiles.length} master profile{profiles.length === 1 ? "" : "s"}
          </div>
        </Card>
      </div>

      {/* Recent Runs */}
      <Card>
        <CardHeader
          title="Recent tailoring runs"
          description="Open any run to review diff highlights, edit structured bullets or raw LaTeX, and export clean PDFs"
          action={
            <Link href="/tailor/history" className={buttonClasses("secondary", "sm")}>
              All runs
            </Link>
          }
        />
        <div className="p-5">
          {runs.length === 0 ? (
            <EmptyState
              title="No tailoring runs yet"
              description="Import a verified career profile or upload your resume PDF on the New Tailoring page to run your first tailoring."
              action={
                <Link href="/tailor/new" className={buttonClasses("primary", "sm")}>
                  <FilePlus2 className="w-3.5 h-3.5" />
                  New tailoring
                </Link>
              }
            />
          ) : (
            <div className="divide-y divide-[var(--border)]">
              {runs.slice(0, 8).map((r) => (
                <div
                  key={r.run_id}
                  className="py-3 flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="min-w-0">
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
                    <div className="text-xs text-[var(--ink-muted)] mt-0.5">
                      {r.company} • {formatIST(r.submitted_at)} • {r.status}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 text-xs font-mono tabular-nums">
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
                          : r.factual_status === "REVIEW_REQUIRED"
                            ? "bg-[var(--status-warn-bg)] text-[var(--status-warn)] border-[var(--status-warn-border)]"
                            : "bg-[var(--status-danger-bg)] text-[var(--status-danger)] border-[var(--status-danger-border)]"
                      }`}
                    >
                      {r.factual_status}
                    </span>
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
