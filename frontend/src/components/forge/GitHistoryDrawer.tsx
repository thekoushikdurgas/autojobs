"use client";

import { useEffect, useState } from "react";
import { GitCommitHorizontal, RotateCcw, X } from "lucide-react";
import { Button, StatusBanner } from "@/components/ui/primitives";
import { forgeApi } from "@/lib/forge-api";
import type { GitRevision } from "@/lib/forge-types";

export function GitHistoryDrawer({
  runId,
  open,
  revisions,
  onClose,
  onRollback,
}: {
  runId: string;
  open: boolean;
  revisions: GitRevision[];
  onClose: () => void;
  onRollback: (targetHash: string) => Promise<void>;
}) {
  const [diffText, setDiffText] = useState("");
  const [loadingDiff, setLoadingDiff] = useState(false);
  const [rollingBack, setRollingBack] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!open || revisions.length < 2) {
      setDiffText("");
      return;
    }
    setLoadingDiff(true);
    setErr(null);
    forgeApi
      .getDiff(runId)
      .then((res) => setDiffText(res.diff || ""))
      .catch((e: Error) => setErr(e.message))
      .finally(() => setLoadingDiff(false));
  }, [open, runId, revisions.length]);

  if (!open) return null;

  async function handleInspectPair(fromHash: string, toHash: string) {
    setLoadingDiff(true);
    setErr(null);
    try {
      const res = await forgeApi.getDiff(runId, fromHash, toHash);
      setDiffText(res.diff || "(No differences)");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load diff");
    } finally {
      setLoadingDiff(false);
    }
  }

  async function handleRollback(hash: string) {
    setRollingBack(hash);
    setErr(null);
    try {
      await onRollback(hash);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Rollback failed");
    } finally {
      setRollingBack(null);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-label="Git revision history"
    >
      <div className="w-full max-w-2xl bg-[var(--surface)] border-l border-[var(--border)] h-full flex flex-col shadow-2xl">
        <div className="px-5 py-4 border-b border-[var(--border)] flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-[var(--ink)]">
              Git revision history ({revisions.length})
            </h2>
            <p className="text-xs text-[var(--ink-muted)]">
              Non-destructive commits for every pipeline pass, structured sync, and LaTeX edit
            </p>
          </div>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close history drawer">
            <X className="w-4 h-4" />
          </Button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {err && <StatusBanner tone="danger">{err}</StatusBanner>}

          <div className="space-y-2">
            {revisions.map((rev, idx) => (
              <div
                key={rev.hash}
                className="rounded-[var(--radius-md)] border border-[var(--border)] p-3 flex flex-wrap items-center justify-between gap-2"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-xs">
                    <GitCommitHorizontal className="w-3.5 h-3.5 text-[var(--signal)] shrink-0" />
                    <span className="font-mono font-semibold text-[var(--ink)]">
                      {rev.hash.slice(0, 8)}
                    </span>
                    {idx === 0 && (
                      <span className="px-1.5 py-0.5 rounded bg-[var(--signal-soft)] text-[var(--signal)] border border-[var(--signal-border)] text-[10px] font-semibold">
                        HEAD
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-[var(--ink-secondary)] mt-1 break-words">
                    {rev.message}
                  </div>
                  <div className="text-[11px] font-mono text-[var(--ink-muted)] mt-0.5">
                    {rev.timestamp}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {idx < revisions.length - 1 && (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => handleInspectPair(revisions[idx + 1].hash, rev.hash)}
                    >
                      Diff vs prev
                    </Button>
                  )}
                  {idx > 0 && (
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={rollingBack === rev.hash}
                      onClick={() => handleRollback(rev.hash)}
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                      {rollingBack === rev.hash ? "Restoring..." : "Restore"}
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)] mb-2">
              Unified diff
            </h3>
            {loadingDiff ? (
              <p className="text-xs text-[var(--ink-muted)]">Loading diff...</p>
            ) : !diffText ? (
              <p className="text-xs text-[var(--ink-muted)]">
                Select a revision pair or create another edit to inspect unified diffs.
              </p>
            ) : (
              <pre className="text-[11px] font-mono bg-[var(--surface-subtle)] border border-[var(--border)] rounded-[var(--radius-md)] p-3 overflow-x-auto max-h-96 whitespace-pre">
                {diffText}
              </pre>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
