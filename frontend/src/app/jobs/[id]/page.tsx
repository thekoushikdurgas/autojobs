"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { AlertTriangle, ArrowLeft, ExternalLink, FileCode2, Send } from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { EligibilityBadge, ScoreBadge } from "@/components/ui/ScoreBadge";
import { ScoreBar } from "@/components/ui/ScoreBar";
import {
  Card,
  CardHeader,
  EmptyState,
  Skeleton,
  StatusBanner,
  StatusPill,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { forgeApi } from "@/lib/forge-api";
import { outreachApi } from "@/lib/outreach-api";
import type { RunListItem } from "@/lib/forge-types";
import { formatIST } from "@/lib/format";
import type { JobDetail, JobMatch } from "@/lib/types";

function parseWeights(match: JobMatch): {
  skills: string;
  responsibilities: string;
  experience: string;
  title: string;
} {
  const formula = match.explanation_json?.formula || "";
  const m = formula.match(
    /([\d.]+)\*S\s*\+\s*([\d.]+)\*R\s*\+\s*([\d.]+)\*E\s*\+\s*([\d.]+)\*T/
  );
  if (!m) {
    return { skills: "35%", responsibilities: "30%", experience: "20%", title: "15%" };
  }
  return {
    skills: `${Math.round(Number(m[1]) * 100)}%`,
    responsibilities: `${Math.round(Number(m[2]) * 100)}%`,
    experience: `${Math.round(Number(m[3]) * 100)}%`,
    title: `${Math.round(Number(m[4]) * 100)}%`,
  };
}

export default function JobDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [linkedRuns, setLinkedRuns] = useState<RunListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const referralDialogRef = useRef<HTMLDialogElement | null>(null);
  const referralTitleId = useId();
  const [quickSendingMode, setQuickSendingMode] = useState<"manual_approval" | "authorized_automatic">("manual_approval");
  const [quickCreating, setQuickCreating] = useState(false);
  const [quickError, setQuickError] = useState<string | null>(null);

  useEffect(() => {
    const dialog = referralDialogRef.current;
    if (!dialog || "closedBy" in HTMLDialogElement.prototype) return;
    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) dialog.close();
    };
    dialog.addEventListener("pointerdown", onDown);
    dialog.addEventListener("pointerup", onUp);
    return () => {
      dialog.removeEventListener("pointerdown", onDown);
      dialog.removeEventListener("pointerup", onUp);
    };
  }, []);

  async function handleQuickCreateCampaign() {
    if (!job) return;
    setQuickCreating(true);
    setQuickError(null);
    try {
      const camp = await outreachApi.createCampaign({
        name: `${job.company_name} — ${job.title}`.slice(0, 120),
        campaign_type: "job_referral",
        sending_mode: quickSendingMode,
        attach_tailored_pdf: linkedRuns.length > 0,
        company_ids: [job.company_id],
      });
      await outreachApi.activateCampaign(camp.id);
      if (quickSendingMode === "authorized_automatic") {
        await outreachApi.authorizeAutoSend(camp.id, {
          reason: `Authorized from job #${job.id} detail quick-start`,
        });
      }
      await outreachApi.runDiscovery(camp.id, true, false);
      referralDialogRef.current?.close();
      router.push(`/outreach/campaigns/${camp.id}`);
    } catch (err) {
      setQuickError(err instanceof ApiError ? err.message : "Could not create referral campaign.");
    } finally {
      setQuickCreating(false);
    }
  }

  useEffect(() => {
    if (!params?.id) return;
    setLoading(true);
    setError(null);
    const jobNum = Number(params.id);
    Promise.all([
      apiFetch<JobDetail>(`/api/v1/jobs/${params.id}`)
        .then(setJob)
        .catch((err) => {
          setJob(null);
          setError(
            err instanceof ApiError
              ? err.message
              : `Could not load job #${params.id}. It may have been removed.`
          );
        }),
      Number.isFinite(jobNum)
        ? forgeApi
            .listRuns({ job_posting_id: jobNum })
            .then(setLinkedRuns)
            .catch(() => setLinkedRuns([]))
        : Promise.resolve(),
    ]).finally(() => setLoading(false));
  }, [params?.id]);

  const weights = job?.latest_match ? parseWeights(job.latest_match) : null;

  return (
    <AppShell
      title={job ? job.title : "Job detail"}
      subtitle={
        job
          ? `${job.company_name} / ${job.locations.join(", ") || "Unknown"} (${job.work_mode})`
          : undefined
      }
      actions={
        <>
          <Link href="/jobs" className={buttonClasses("secondary", "sm")}>
            <ArrowLeft className="w-3.5 h-3.5" />
            Back to jobs
          </Link>
          {job && (
            <>
              <Link
                href={`/tailor/new?jobId=${job.id}`}
                className={buttonClasses("secondary", "sm")}
              >
                <FileCode2 className="w-3.5 h-3.5" />
                Tailor resume
              </Link>
              <button
                type="button"
                onClick={() => referralDialogRef.current?.showModal()}
                className={buttonClasses("secondary", "sm")}
              >
                <Send className="w-3.5 h-3.5" />
                Start referral outreach
              </button>
              {job.apply_url && (
                <a
                  href={job.apply_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={buttonClasses("primary", "sm")}
                >
                  Apply now
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              )}
            </>
          )}
        </>
      }
    >
      {error && (
        <div className="space-y-4">
          <StatusBanner tone="danger">{error}</StatusBanner>
          <Card>
            <EmptyState
              title="Job listing unavailable"
              description="Return to the discovered jobs table to browse active openings."
              action={
                <Link href="/jobs" className={buttonClasses("primary", "sm")}>
                  <ArrowLeft className="w-3.5 h-3.5" />
                  Back to jobs
                </Link>
              }
            />
          </Card>
        </div>
      )}

      {loading && !job && !error ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Card className="lg:col-span-2 p-6 space-y-4">
            <Skeleton className="h-6 w-2/3" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-5/6" />
            <Skeleton className="h-40 w-full" />
          </Card>
          <Card className="p-6 space-y-4">
            <Skeleton className="h-8 w-28" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-full" />
          </Card>
        </div>
      ) : (
        job && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
            {/* Left: Description & History */}
            <div className="lg:col-span-2 space-y-6 min-w-0">
              <Card className="p-6">
                <div className="flex flex-wrap items-center gap-2 mb-4">
                  <ScoreBadge score={job.latest_score} />
                  <EligibilityBadge status={job.location_eligibility} />
                  <StatusPill status={job.status} />
                  {job.employment_type && (
                    <span className="px-2.5 py-0.5 rounded-full bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink-secondary)] text-xs font-medium">
                      {job.employment_type}
                    </span>
                  )}
                  {job.experience_text && (
                    <span className="px-2.5 py-0.5 rounded-full bg-[var(--status-info-bg)] border border-[var(--status-info-border)] text-[var(--status-info)] text-xs font-medium">
                      Exp: {job.experience_text}
                    </span>
                  )}
                  {job.repost_of_job_id && (
                    <Link
                      href={`/jobs/${job.repost_of_job_id}`}
                      className="px-2.5 py-0.5 rounded-full bg-[var(--signal-soft)] border border-[var(--signal-border)] text-[var(--signal-hover)] text-xs font-medium hover:underline"
                    >
                      Repost of #{job.repost_of_job_id}
                    </Link>
                  )}
                </div>

                <div className="flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-[var(--ink-muted)] font-mono tabular-nums pb-4 mb-5 border-b border-[var(--border)]">
                  <span>First seen {formatIST(job.first_seen_at)}</span>
                  <span>Last seen {formatIST(job.last_seen_at)}</span>
                  {job.source_published_at && (
                    <span>Published {formatIST(job.source_published_at)}</span>
                  )}
                  {job.source_job_id && (
                    <span className="[overflow-wrap:anywhere]">ID {job.source_job_id}</span>
                  )}
                </div>

                {job.location_reason && (
                  <p className="text-xs text-[var(--ink-secondary)] bg-[var(--surface-subtle)] rounded-[var(--radius-sm)] px-3 py-2 mb-5">
                    Location filter reason: {job.location_reason}
                  </p>
                )}

                <h2 className="text-sm font-semibold text-[var(--ink)] mb-2.5">
                  Job description
                </h2>
                <div className="text-sm text-[var(--ink-secondary)] whitespace-pre-wrap [overflow-wrap:anywhere] leading-relaxed max-w-[74ch]">
                  {job.description || "No description extracted from source."}
                </div>
              </Card>

              <Card>
                <CardHeader
                  title={`Lifecycle events (${job.events.length})`}
                  description="Discovery, update, closure, and repost audit trail"
                />
                <div className="p-5 space-y-4">
                  <div className="space-y-2 text-xs">
                    {job.events.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex items-center justify-between gap-3 border border-[var(--border)] rounded-[var(--radius-md)] px-3.5 py-2.5"
                      >
                        <span className="flex items-center gap-2.5 font-medium capitalize text-[var(--ink)]">
                          <span
                            className={`w-2 h-2 rounded-full shrink-0 ${
                              ev.event_type === "discovered"
                                ? "bg-[var(--signal)]"
                                : ev.event_type === "closed"
                                  ? "bg-[var(--status-danger)]"
                                  : "bg-[var(--ink-muted)]"
                            }`}
                            aria-hidden="true"
                          />
                          {ev.event_type.replace("_", " ")}
                        </span>
                        <span className="font-mono text-[var(--ink-muted)] tabular-nums shrink-0">
                          {formatIST(ev.created_at)}
                        </span>
                      </div>
                    ))}
                  </div>

                  {job.snapshots.length > 0 && (
                    <div className="pt-4 border-t border-[var(--border)]">
                      <h3 className="font-semibold text-[var(--ink)] text-sm mb-2.5">
                        Saved snapshots ({job.snapshots.length})
                      </h3>
                      <div className="space-y-2">
                        {job.snapshots.map((snap, idx) => (
                          <details
                            key={snap.id}
                            className="rounded-[var(--radius-md)] border border-[var(--border)] px-3.5 py-2.5 text-xs"
                          >
                            <summary className="cursor-pointer flex items-center justify-between gap-2 font-medium text-[var(--ink)]">
                              <span className="truncate">
                                Snapshot #{job.snapshots.length - idx} — {snap.title}
                              </span>
                              <span className="font-mono text-[var(--ink-muted)] font-normal tabular-nums shrink-0">
                                {formatIST(snap.captured_at)}
                              </span>
                            </summary>
                            <div className="mt-2.5 pt-2.5 border-t border-[var(--border)] space-y-1.5 text-[var(--ink-secondary)]">
                              <div>
                                Locations: {snap.locations_json.join(", ") || "Unknown"} (
                                {snap.work_mode})
                              </div>
                              <div className="font-mono text-[11px] text-[var(--ink-muted)] [overflow-wrap:anywhere]">
                                Hash {snap.content_hash.slice(0, 16)}...
                              </div>
                              {snap.description && (
                                <p className="whitespace-pre-wrap [overflow-wrap:anywhere] max-h-44 overflow-y-auto bg-[var(--surface-subtle)] p-2.5 rounded-[var(--radius-sm)] leading-relaxed">
                                  {snap.description}
                                </p>
                              )}
                            </div>
                          </details>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </Card>
            </div>

            {/* Right: Signature Explainable Match Breakdown */}
            <div className="space-y-6 lg:sticky lg:top-24 min-w-0">
              <Card>
                <CardHeader
                  title="Explainable match breakdown"
                  description="Weighted resume alignment score"
                />
                <div className="p-5 space-y-5">
                  {!job.latest_match || !weights ? (
                    <p className="text-sm text-[var(--ink-muted)] leading-relaxed">
                      Not scored yet. This role either did not pass location eligibility or no
                      active resume profile was present during ingestion.
                    </p>
                  ) : (
                    <>
                      <div className="flex items-baseline justify-between gap-2 pb-4 border-b border-[var(--border)]">
                        <div className="text-4xl font-bold text-[var(--ink)] tabular-nums tracking-tight">
                          {job.latest_match.total_score.toFixed(1)}%
                        </div>
                        <span className="text-xs font-mono text-[var(--ink-muted)]">
                          Profile v{job.latest_match.profile_version}
                        </span>
                      </div>

                      <div className="space-y-3.5">
                        <ScoreBar
                          label="Technical skills"
                          subtitle={weights.skills}
                          value={job.latest_match.skills_score}
                        />
                        <ScoreBar
                          label="Responsibilities"
                          subtitle={weights.responsibilities}
                          value={job.latest_match.responsibilities_score}
                        />
                        <ScoreBar
                          label="Experience level"
                          subtitle={weights.experience}
                          value={job.latest_match.experience_score}
                        />
                        <ScoreBar
                          label="Title similarity"
                          subtitle={weights.title}
                          value={job.latest_match.title_score}
                        />
                      </div>

                      {job.latest_match.mandatory_blockers_json.length > 0 && (
                        <div className="rounded-[var(--radius-md)] bg-[var(--status-danger-bg)] border border-[var(--status-danger-border)] p-3.5 text-xs text-[var(--status-danger)] space-y-1.5">
                          <div className="font-semibold flex items-center gap-1.5">
                            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                            Potential blockers
                          </div>
                          <ul className="list-disc pl-4 space-y-1">
                            {job.latest_match.mandatory_blockers_json.map((b, i) => (
                              <li key={i} className="leading-relaxed">
                                {b}
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      <div>
                        <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)] mb-2">
                          Matched skills ({job.latest_match.matched_skills_json.length})
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {job.latest_match.matched_skills_json.length === 0 ? (
                            <span className="text-xs text-[var(--ink-muted)]">None</span>
                          ) : (
                            job.latest_match.matched_skills_json.map((s) => (
                              <span
                                key={s}
                                className="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--status-ok-bg)] text-[var(--status-ok)] border border-[var(--status-ok-border)] text-xs font-medium"
                              >
                                {s}
                              </span>
                            ))
                          )}
                        </div>
                      </div>

                      <div>
                        <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)] mb-2">
                          Missing or weak skills ({job.latest_match.missing_skills_json.length})
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {job.latest_match.missing_skills_json.length === 0 ? (
                            <span className="text-xs text-[var(--ink-muted)]">None</span>
                          ) : (
                            job.latest_match.missing_skills_json.map((s) => (
                              <span
                                key={s}
                                className="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--status-warn-bg)] text-[var(--status-warn)] border border-[var(--status-warn-border)] text-xs font-medium"
                              >
                                {s}
                              </span>
                            ))
                          )}
                        </div>
                      </div>
                    </>
                  )}
                </div>
              </Card>

              <Card>
                <CardHeader
                  title={`Tailored resumes (${linkedRuns.length})`}
                  description="Resume Forge runs generated for this listing"
                  action={
                    <Link
                      href={`/tailor/new?jobId=${job.id}`}
                      className={buttonClasses("secondary", "sm")}
                    >
                      Tailor
                    </Link>
                  }
                />
                <div className="p-4 space-y-2 text-xs">
                  {linkedRuns.length === 0 ? (
                    <p className="text-[var(--ink-muted)]">
                      No tailored resume yet. Click <strong>Tailor resume</strong> to generate a
                      grounded LaTeX resume for this role.
                    </p>
                  ) : (
                    linkedRuns.map((r) => (
                      <Link
                        key={r.run_id}
                        href={`/tailor/runs/${encodeURIComponent(r.run_id)}`}
                        className="block rounded-[var(--radius-md)] border border-[var(--border)] p-3 hover:border-[var(--signal-border)] hover:bg-[var(--signal-soft)]/50 transition-colors"
                      >
                        <div className="flex items-center justify-between gap-2 font-medium text-[var(--ink)]">
                          <span className="truncate font-mono">{r.run_id}</span>
                          <span className="font-mono tabular-nums text-[var(--signal)] shrink-0">
                            {r.coverage.toFixed(1)}%
                          </span>
                        </div>
                        <div className="text-[var(--ink-muted)] mt-1">
                          {r.status} • {r.factual_status} • {formatIST(r.submitted_at)}
                        </div>
                      </Link>
                    ))
                  )}
                </div>
              </Card>
            </div>
          </div>
        )
      )}

      <dialog
        ref={referralDialogRef}
        aria-labelledby={referralTitleId}
        {...({ closedby: "any" } as Record<string, string>)}
        className="m-auto w-full max-w-md rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-0 shadow-[var(--shadow-elevated)] text-[var(--ink)]"
      >
        <div className="p-6 space-y-4">
          <h1 id={referralTitleId} className="text-base font-semibold">
            Start Referral Outreach
          </h1>
          <p className="text-xs text-[var(--ink-secondary)]">
            Launch a 30-day weekly referral campaign for{" "}
            <strong>{job?.company_name}</strong> (minimum 65% match, top qualifying role per verified employee).
          </p>
          {quickError && <StatusBanner tone="danger">{quickError}</StatusBanner>}
          <fieldset className="space-y-2.5">
            <legend className="text-xs font-medium text-[var(--ink)] mb-1.5">Sending mode</legend>
            <label className="flex items-start gap-2.5 rounded-[var(--radius-md)] border border-[var(--border)] p-3 text-xs text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)]/60 transition-colors cursor-pointer">
              <input
                type="radio"
                name="quick-sending-mode"
                checked={quickSendingMode === "manual_approval"}
                onChange={() => setQuickSendingMode("manual_approval")}
                className="accent-[var(--signal)] mt-0.5"
                autoFocus
              />
              <span>
                <strong className="text-[var(--ink)]">Manual Approval</strong> — review and approve every draft before sending
              </span>
            </label>
            <label className="flex items-start gap-2.5 rounded-[var(--radius-md)] border border-[var(--border)] p-3 text-xs text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)]/60 transition-colors cursor-pointer">
              <input
                type="radio"
                name="quick-sending-mode"
                checked={quickSendingMode === "authorized_automatic"}
                onChange={() => setQuickSendingMode("authorized_automatic")}
                className="accent-[var(--signal)] mt-0.5"
              />
              <span>
                <strong className="text-[var(--ink)]">Authorized Auto-Send</strong> — automatically send safe drafts and due follow-ups
              </span>
            </label>
          </fieldset>
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[var(--border)]">
            <Link
              href={job ? `/outreach/campaigns/new?companyId=${job.company_id}&jobId=${job.id}` : "/outreach/campaigns/new"}
              className="text-xs font-medium text-[var(--signal)] hover:underline"
            >
              Open full campaign setup →
            </Link>
            <div className="flex items-center gap-2">
              <form method="dialog">
                <button type="submit" value="cancel" className={buttonClasses("secondary", "sm")}>
                  Cancel
                </button>
              </form>
              <button
                type="button"
                disabled={quickCreating}
                onClick={handleQuickCreateCampaign}
                className={buttonClasses("primary", "sm")}
              >
                {quickCreating ? "Launching…" : "Launch & Discover"}
              </button>
            </div>
          </div>
        </div>
      </dialog>
    </AppShell>
  );
}
