"use client";

import { useEffect, useState } from "react";
import { GitCommitHorizontal, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import { Drawer } from "@/components/ui/overlays";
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
      toast.success(`Restored revision ${hash.slice(0, 8)}.`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Rollback failed");
    } finally {
      setRollingBack(null);
    }
  }

  return (
    <Drawer
      open={open}
      onClose={onClose}
      title={`Git revision history (${revisions.length})`}
      description="Non-destructive commits for every pipeline pass, structured sync, and LaTeX edit"
      maxWidth="max-w-2xl"
    >
      <div className="p-5 space-y-5">
        {err && <StatusBanner tone="danger">{err}</StatusBanner>}

        <div className="space-y-2">
          {revisions.map((rev, idx) => (
            <div
              key={rev.hash}
              className="rounded-[var(--radius-md)] border border-[var(--border)] p-3 flex flex-wrap items-center justify-between gap-2"
            >
              <div className="min-w-0 flex-1">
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
                <div className="text-[11px] font-mono text-[var(--ink-muted)] mt-0.5 tabular-nums">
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
    </Drawer>
  );
}
