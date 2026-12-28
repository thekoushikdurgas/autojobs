"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  Download,
  FileCode2,
  GitBranch,
  RefreshCw,
  RotateCcw,
  Save,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import { GitHistoryDrawer } from "@/components/forge/GitHistoryDrawer";
import { ResumeSheetPreview } from "@/components/forge/ResumeSheetPreview";
import { ScoreRing } from "@/components/forge/ScoreRing";
import { ScoreBar } from "@/components/ui/ScoreBar";
import { ConfirmDialog, SegmentedTabs } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  Skeleton,
  StatusBanner,
  Textarea,
  buttonClasses,
} from "@/components/ui/primitives";
import { forgeApi } from "@/lib/forge-api";
import type { RunDetailResponse, TailoredResume } from "@/lib/forge-types";

type LeftTab = "diff" | "structured" | "latex";

function WorkbenchInner() {
  const params = useParams<{ id: string }>();
  const runId = params.id;
  const router = useRouter();
  const searchParams = useSearchParams();

  const urlTab = searchParams.get("tab");
  const activeTab: LeftTab =
    urlTab === "structured" || urlTab === "latex" ? urlTab : "diff";

  const [detail, setDetail] = useState<RunDetailResponse | null>(null);
  const [structuredDraft, setStructuredDraft] = useState<TailoredResume | null>(null);
  const [latexDraft, setLatexDraft] = useState("");
  const [rawLatexDirty, setRawLatexDirty] = useState(false);
  const [structuredDirty, setStructuredDirty] = useState(false);
  const [showDiffHighlights, setShowDiffHighlights] = useState(true);
  const [previewMode, setPreviewMode] = useState<"sheet" | "pdf">("sheet");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [pendingOverwrite, setPendingOverwrite] = useState<{
    resume: TailoredResume;
    message?: string;
  } | null>(null);

  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [compiling, setCompiling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pdfNonce, setPdfNonce] = useState(0);

  const loadRun = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await forgeApi.getRun(runId);
      setDetail(data);
      setStructuredDraft(data.result.tailored_resume);
      setLatexDraft(data.review_tex);
      setRawLatexDirty(false);
      setStructuredDirty(false);
      setPdfNonce((n) => n + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tailoring run");
    } finally {
      setLoading(false);
    }
  }, [runId]);

  useEffect(() => {
    void loadRun();
  }, [loadRun]);

  function switchTab(nextTab: LeftTab) {
    const sp = new URLSearchParams(searchParams.toString());
    sp.set("tab", nextTab);
    router.replace(`/tailor/runs/${encodeURIComponent(runId)}?${sp.toString()}`, {
      scroll: false,
    });
  }

  const executeCommitStructured = useCallback(
    async (nextResume: TailoredResume, message?: string) => {
      setSyncing(true);
      setError(null);
      try {
        const updated = await forgeApi.syncStructured(runId, nextResume, message);
        setDetail(updated);
        setStructuredDraft(updated.result.tailored_resume);
        setLatexDraft(updated.review_tex);
        setRawLatexDirty(false);
        setStructuredDirty(false);
        setPendingOverwrite(null);
        setPdfNonce((n) => n + 1);
        toast.success("Synced structured edits and committed to Git history.");
      } catch (err) {
        toast.error(err instanceof Error ? err.message : "Structured sync failed");
      } finally {
        setSyncing(false);
      }
    },
    [runId]
  );

  const commitStructured = useCallback(
    (nextResume: TailoredResume, message?: string) => {
      if (rawLatexDirty) {
        setPendingOverwrite({ resume: nextResume, message });
        return;
      }
      void executeCommitStructured(nextResume, message);
    },
    [rawLatexDirty, executeCommitStructured]
  );

  const commitLatex = useCallback(async () => {
    setSyncing(true);
    setError(null);
    try {
      const updated = await forgeApi.syncLatex(runId, latexDraft);
      setDetail(updated);
      setLatexDraft(updated.review_tex);
      setRawLatexDirty(false);
      setPdfNonce((n) => n + 1);
      toast.success("Saved and re-scored LaTeX.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "LaTeX sync failed");
    } finally {
      setSyncing(false);
    }
  }, [runId, latexDraft]);

  // Cmd/Ctrl+S saves active editor tab
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
        if (activeTab === "latex" && rawLatexDirty) {
          e.preventDefault();
          void commitLatex();
        } else if (activeTab === "structured" && structuredDirty && structuredDraft) {
          e.preventDefault();
          commitStructured(structuredDraft);
        }
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeTab, rawLatexDirty, structuredDirty, structuredDraft, commitLatex, commitStructured]);

  async function handleCompile(mode: "review" | "clean") {
    setCompiling(true);
    setError(null);
    try {
      await forgeApi.compilePDF(runId, mode);
      await loadRun();
      toast.success(`Compiled ${mode} PDF.`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "LaTeX compilation failed");
    } finally {
      setCompiling(false);
    }
  }

  function revertBulletToOriginal(workIdx: number, bulletIdx: number) {
    if (!structuredDraft) return;
    const copy = structuredClone(structuredDraft);
    const b = copy.work[workIdx].bullets[bulletIdx];
    b.tailored_text = b.original_text;
    b.change_type = "unchanged";
    setStructuredDraft(copy);
    commitStructured(copy, `revert bullet ${b.source_bullet_id} to original`);
  }

  const finalScore = detail?.result.final_score;
  const pdfMode = showDiffHighlights ? "review" : "clean";
  const hasCurrentPdf =
    pdfMode === "review" ? Boolean(detail?.has_review_pdf) : Boolean(detail?.has_clean_pdf);

  return (
    <AppShell
      title={detail ? `${detail.result.job.title}` : "Tailoring workbench"}
      subtitle={
        detail
          ? `${detail.result.job.company} • Run ${detail.result.run_id} • ${detail.result.passes_used} pass(es)`
          : undefined
      }
      actions={
        detail && (
          <>
            {(rawLatexDirty || structuredDirty) && (
              <span className="px-2.5 py-1 rounded-full bg-[var(--status-warn-bg)] text-[var(--status-warn)] border border-[var(--status-warn-border)] text-xs font-medium">
                Unsaved edits
              </span>
            )}
            <Link href="/tailor/history" className={buttonClasses("secondary", "sm")}>
              <ArrowLeft className="w-3.5 h-3.5" />
              All runs
            </Link>
            <Button variant="secondary" size="sm" onClick={() => setHistoryOpen(true)}>
              <GitBranch className="w-3.5 h-3.5" />
              Git history ({detail.revisions.length})
            </Button>
            <a
              href={forgeApi.texUrl(runId, "clean", true)}
              className={buttonClasses("secondary", "sm")}
            >
              <FileCode2 className="w-3.5 h-3.5" />
              Clean .tex
            </a>
            {detail.has_clean_pdf && (
              <a
                href={forgeApi.pdfUrl(runId, "clean", true, pdfNonce)}
                className={buttonClasses("primary", "sm")}
              >
                <Download className="w-3.5 h-3.5" />
                Clean PDF
              </a>
            )}
          </>
        )
      }
    >
      {error && (
        <StatusBanner tone="danger" className="mb-4">
          {error}
        </StatusBanner>
      )}

      {loading || !detail || !structuredDraft || !finalScore ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card className="p-6 space-y-4">
            <Skeleton className="h-8 w-1/2" />
            <Skeleton className="h-48 w-full" />
          </Card>
          <Card className="p-6 space-y-4">
            <Skeleton className="h-8 w-1/2" />
            <Skeleton className="h-96 w-full" />
          </Card>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Three-Score Strip */}
          <Card className="p-5">
            <div className="grid grid-cols-1 md:grid-cols-4 gap-5 items-center">
              <div className="flex flex-wrap items-center gap-5">
                <ScoreRing
                  value={finalScore.requirement_coverage.overall}
                  label="Coverage"
                  sublabel="JD requirements"
                  layout="horizontal"
                  size={60}
                />
                <ScoreRing
                  value={finalScore.resume_quality.score}
                  label="Quality"
                  sublabel="Clarity & impact"
                  layout="horizontal"
                  size={60}
                />
              </div>
              <div className="space-y-2.5 md:col-span-2">
                <ScoreBar
                  label="Keyword match"
                  value={finalScore.requirement_coverage.keyword_match}
                />
                <ScoreBar
                  label="Mandatory skills coverage"
                  value={finalScore.requirement_coverage.skills_coverage}
                />
              </div>
              <div className="space-y-1.5 text-xs md:border-l md:border-[var(--border)] md:pl-5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[var(--ink)]">Factual confidence</span>
                  <span
                    className={`inline-block px-2 py-0.5 rounded-full font-mono text-[11px] font-semibold border ${
                      finalScore.factual_confidence.status === "PASS"
                        ? "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border-[var(--status-ok-border)]"
                        : finalScore.factual_confidence.status === "REVIEW_REQUIRED"
                          ? "bg-[var(--status-warn-bg)] text-[var(--status-warn)] border-[var(--status-warn-border)]"
                          : "bg-[var(--status-danger-bg)] text-[var(--status-danger)] border-[var(--status-danger-border)]"
                    }`}
                  >
                    {finalScore.factual_confidence.status}
                  </span>
                </div>
                <div className="text-[var(--ink-muted)] tabular-nums leading-relaxed">
                  {finalScore.factual_confidence.violations.length} violation(s) •{" "}
                  {finalScore.resume_quality.issues.length} quality note(s)
                </div>
              </div>
            </div>
          </Card>

          {/* Split Workbench */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
            {/* Left Pane: Diff / Structured / Raw LaTeX */}
            <Card>
              <div className="px-5 py-3.5 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
                <SegmentedTabs
                  ariaLabel="Workbench editor mode"
                  value={activeTab}
                  onChange={switchTab}
                  options={[
                    { value: "diff", label: "Diff review" },
                    { value: "structured", label: "Structured editor" },
                    { value: "latex", label: "Raw LaTeX" },
                  ]}
                />
              </div>

              <div className="p-5 space-y-4">
                {activeTab === "diff" && (
                  <div className="space-y-4 text-xs">
                    {detail.result.final_eval?.summary && (
                      <div className="rounded-[var(--radius-md)] bg-[var(--signal-soft)]/55 border border-[var(--signal-border)] p-3.5 text-[var(--ink-secondary)]">
                        <div className="flex flex-wrap items-center gap-2 mb-1.5">
                          <Sparkles className="w-3.5 h-3.5 text-[var(--signal)] shrink-0" aria-hidden="true" />
                          <span className="font-semibold text-[var(--ink)]">
                            SDE II evaluator summary
                          </span>
                          <span className="px-1.5 py-0.5 rounded bg-[var(--surface)] border border-[var(--signal-border)] font-mono text-[10px] font-medium text-[var(--signal)]">
                            {finalScore.factual_confidence.status === "PASS"
                              ? "100% Grounded"
                              : finalScore.factual_confidence.status}
                          </span>
                        </div>
                        <p className="leading-relaxed">{detail.result.final_eval.summary}</p>
                      </div>
                    )}

                    <div className="flex items-center justify-between gap-2 px-0.5">
                      <span className="font-semibold text-[var(--ink)]">
                        Work Experience Bullets
                      </span>
                      <span className="font-mono text-[11px] text-[var(--ink-muted)] tabular-nums">
                        {structuredDraft.work.reduce(
                          (acc, w) => acc + w.bullets.filter((b) => b.change_type === "reworded").length,
                          0
                        )}{" "}
                        modified • {finalScore.factual_confidence.violations.length} violation(s)
                      </span>
                    </div>

                    {structuredDraft.work.map((w, wi) => (
                      <div
                        key={w.source_entry_id}
                        className="rounded-[var(--radius-md)] border border-[var(--border)] p-3.5 space-y-2.5"
                      >
                        <div className="font-semibold text-[var(--ink)]">
                          {w.title} <span className="font-normal text-[var(--ink-muted)]">• {w.company}</span>
                        </div>
                        {w.bullets.map((b, bi) => (
                          <div
                            key={b.source_bullet_id}
                            className="border-t border-[var(--border)] pt-2.5 space-y-1.5"
                          >
                            {b.change_type === "reworded" ? (
                              <>
                                <div className="flex items-center justify-between gap-2">
                                  <span className="text-[10px] font-mono uppercase tracking-wider text-[var(--signal)]">
                                    Reworded
                                  </span>
                                  <Button
                                    variant="ghost"
                                    size="sm"
                                    disabled={syncing}
                                    onClick={() => revertBulletToOriginal(wi, bi)}
                                    className="h-6 px-2 text-[11px]"
                                  >
                                    <RotateCcw className="w-3 h-3" />
                                    Revert to original
                                  </Button>
                                </div>
                                <div className="bg-[var(--diff-remove-bg)]/75 line-through px-2 py-1 rounded text-[var(--diff-ink)] leading-relaxed">
                                  {b.original_text}
                                </div>
                                <div className="bg-[var(--diff-add-bg)]/75 px-2 py-1 rounded text-[var(--diff-ink)] leading-relaxed">
                                  {b.tailored_text}
                                </div>
                              </>
                            ) : (
                              <div className="text-[var(--ink-secondary)] leading-relaxed">{b.tailored_text}</div>
                            )}
                          </div>
                        ))}
                      </div>
                    ))}
                  </div>
                )}

                {activeTab === "structured" && (
                  <div className="space-y-4">
                    <div>
                      <div className="text-xs font-semibold text-[var(--ink)] mb-1">Summary</div>
                      <Textarea
                        aria-label="Tailored summary"
                        rows={3}
                        value={structuredDraft.summary}
                        onChange={(e) => {
                          setStructuredDraft({ ...structuredDraft, summary: e.target.value });
                          setStructuredDirty(true);
                        }}
                      />
                    </div>
                    {structuredDraft.work.map((w, wi) => (
                      <div
                        key={w.source_entry_id}
                        className="rounded-[var(--radius-md)] border border-[var(--border)] p-3.5 space-y-2.5"
                      >
                        <div className="text-xs font-semibold text-[var(--ink)]">
                          {w.title} — {w.company}
                        </div>
                        {w.bullets.map((b, bi) => (
                          <Textarea
                            key={b.source_bullet_id}
                            aria-label={`Tailored bullet ${bi + 1} for ${w.company}`}
                            rows={2}
                            value={b.tailored_text}
                            onChange={(e) => {
                              const copy = structuredClone(structuredDraft);
                              copy.work[wi].bullets[bi].tailored_text = e.target.value;
                              copy.work[wi].bullets[bi].change_type =
                                e.target.value.trim() === b.original_text.trim()
                                  ? "unchanged"
                                  : "reworded";
                              setStructuredDraft(copy);
                              setStructuredDirty(true);
                            }}
                          />
                        ))}
                      </div>
                    ))}
                    <Button
                      variant="primary"
                      disabled={syncing}
                      onClick={() => commitStructured(structuredDraft)}
                    >
                      <Save className="w-4 h-4" />
                      {syncing ? "Syncing & committing..." : "Sync structured edits"}
                    </Button>
                  </div>
                )}

                {activeTab === "latex" && (
                  <div className="space-y-3">
                    <Textarea
                      aria-label="Raw LaTeX source"
                      rows={24}
                      value={latexDraft}
                      onChange={(e) => {
                        setLatexDraft(e.target.value);
                        setRawLatexDirty(true);
                      }}
                      className="font-mono text-xs"
                    />
                    <div className="flex flex-wrap items-center gap-2">
                      <Button variant="primary" disabled={syncing} onClick={() => void commitLatex()}>
                        <Save className="w-4 h-4" />
                        {syncing ? "Syncing LaTeX..." : "Save & re-score LaTeX"}
                      </Button>
                      <Button
                        variant="secondary"
                        disabled={compiling}
                        onClick={() => handleCompile(pdfMode)}
                      >
                        <RefreshCw className={`w-4 h-4 ${compiling ? "animate-spin" : ""}`} />
                        {compiling ? "Compiling..." : `Compile ${pdfMode} PDF`}
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            </Card>

            {/* Right Pane: Live Resume Preview / Compiled PDF */}
            <Card>
              <CardHeader
                title="Live preview"
                description={
                  detail.latex_compiler
                    ? `LaTeX compiler: ${detail.latex_compiler}`
                    : "HTML sheet preview (install tectonic/pdflatex for PDF compilation)"
                }
                action={
                  <div className="flex flex-wrap items-center gap-2">
                    <label className="flex items-center gap-1.5 text-xs text-[var(--ink-secondary)] cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={showDiffHighlights}
                        onChange={(e) => setShowDiffHighlights(e.target.checked)}
                        className="accent-[var(--signal)] w-4 h-4"
                      />
                      Review highlights
                    </label>
                    {hasCurrentPdf && (
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() =>
                          setPreviewMode((m) => (m === "sheet" ? "pdf" : "sheet"))
                        }
                      >
                        {previewMode === "sheet" ? "Show PDF" : "Show Sheet"}
                      </Button>
                    )}
                  </div>
                }
              />
              <div className="p-4">
                {previewMode === "pdf" && hasCurrentPdf ? (
                  <iframe
                    title="Compiled Resume PDF"
                    src={forgeApi.pdfUrl(runId, pdfMode, false, pdfNonce)}
                    className="w-full h-[760px] rounded-[var(--radius-md)] border border-[var(--border)]"
                  />
                ) : (
                  <ResumeSheetPreview
                    resume={structuredDraft}
                    showDiffHighlights={showDiffHighlights}
                  />
                )}
              </div>
            </Card>
          </div>
        </div>
      )}

      <GitHistoryDrawer
        runId={runId}
        open={historyOpen}
        revisions={detail?.revisions ?? []}
        onClose={() => setHistoryOpen(false)}
        onRollback={async (hash) => {
          const updated = await forgeApi.rollback(runId, hash);
          setDetail(updated);
          setStructuredDraft(updated.result.tailored_resume);
          setLatexDraft(updated.review_tex);
          setRawLatexDirty(false);
          setStructuredDirty(false);
          setPdfNonce((n) => n + 1);
          setHistoryOpen(false);
        }}
      />

      <ConfirmDialog
        open={Boolean(pendingOverwrite)}
        onClose={() => setPendingOverwrite(null)}
        onConfirm={() => {
          if (pendingOverwrite) {
            return executeCommitStructured(pendingOverwrite.resume, pendingOverwrite.message);
          }
        }}
        title="Overwrite manual LaTeX edits?"
        description="You modified the raw LaTeX source. Syncing structured fields will regenerate the .tex file and create a new Git commit (previous LaTeX remains recoverable in Git history)."
        confirmLabel="Sync & overwrite"
        tone="primary"
        busy={syncing}
      />
    </AppShell>
  );
}

export default function TailorRunWorkbenchPage() {
  return (
    <Suspense fallback={null}>
      <WorkbenchInner />
    </Suspense>
  );
}
