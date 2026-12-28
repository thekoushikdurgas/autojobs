"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, BrainCircuit, CheckCircle2, Clock, Loader2, XCircle } from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { Card, CardHeader, StatusBanner, buttonClasses } from "@/components/ui/primitives";
import { forgeApi } from "@/lib/forge-api";
import type { RunProgress } from "@/lib/forge-types";

const STAGE_LABELS = [
  "1. Analyzing JD requirements",
  "2. Baseline score & SDE II evaluation",
  "3. Bounded Loop A tailoring",
  "4. Final verification & LaTeX export",
];

export default function ThinkingPage() {
  const params = useParams<{ id: string }>();
  const runId = params.id;
  const router = useRouter();

  const [progress, setProgress] = useState<RunProgress | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stayOnPage, setStayOnPage] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const traceEndRef = useRef<HTMLDivElement>(null);

  const isCompleted = progress?.status === "completed";
  const isFailed = progress?.status === "failed";
  const isTerminal = isCompleted || isFailed;

  useEffect(() => {
    if (isTerminal) return;
    const startMs = Date.now() - elapsedSec * 1000;
    const timer = window.setInterval(() => {
      setElapsedSec(Math.floor((Date.now() - startMs) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isTerminal]);

  useEffect(() => {
    let cancelled = false;
    let pollId: number | null = null;

    async function poll() {
      try {
        const data = await forgeApi.getRunProgress(runId);
        if (cancelled) return;
        setProgress(data);
        if (data.status === "completed") {
          if (pollId !== null) window.clearInterval(pollId);
          return;
        }
        if (data.status === "failed") {
          setError(data.error || "Tailoring run failed");
          if (pollId !== null) window.clearInterval(pollId);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to fetch live progress");
        }
      }
    }

    void poll();
    pollId = window.setInterval(() => {
      void poll();
    }, 800);

    return () => {
      cancelled = true;
      if (pollId !== null) window.clearInterval(pollId);
    };
  }, [runId]);

  useEffect(() => {
    if (progress?.status !== "completed" || stayOnPage) return;
    const t = window.setTimeout(() => {
      router.push(`/tailor/runs/${encodeURIComponent(runId)}`);
    }, 1200);
    return () => window.clearTimeout(t);
  }, [progress?.status, stayOnPage, router, runId]);

  const events = progress?.events ?? [];
  const currentStage = progress?.current_stage ?? 1;

  useEffect(() => {
    if (events.length > 0 && typeof traceEndRef.current?.scrollIntoView === "function") {
      traceEndRef.current.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [events.length]);

  return (
    <AppShell
      title={isCompleted ? "Tailoring complete" : isFailed ? "Tailoring failed" : "Tailoring in progress"}
      subtitle={`Live LLM reasoning and 4-stage pipeline trace for ${progress?.title || runId}`}
      actions={
        <>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] text-xs font-mono tabular-nums">
            <Clock className="w-3.5 h-3.5" />
            {elapsedSec}s
          </span>
          {isCompleted ? (
            <Link
              href={`/tailor/runs/${encodeURIComponent(runId)}`}
              className={buttonClasses("primary", "sm")}
            >
              Open workbench
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          ) : (
            <Link href="/tailor/new" className={buttonClasses("secondary", "sm")}>
              Back to new tailoring
            </Link>
          )}
        </>
      }
    >
      {error && (
        <StatusBanner tone="danger" className="mb-5">
          {error}
        </StatusBanner>
      )}

      {/* 4-Stage Stepper */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
        {STAGE_LABELS.map((label, idx) => {
          const stageNum = idx + 1;
          const done = isCompleted || currentStage > stageNum;
          const active = !isCompleted && !isFailed && currentStage === stageNum;
          const failedHere = isFailed && currentStage === stageNum;
          const stageStatusLabel = done
            ? "done"
            : failedHere
              ? "failed"
              : active
                ? "active"
                : "pending";
          return (
            <Card
              key={label}
              className={`p-4 flex flex-col justify-between gap-2.5 transition-colors ${
                done
                  ? "bg-[var(--status-ok-bg)]/45 border-[var(--status-ok-border)]"
                  : active
                    ? "bg-[var(--signal-soft)]/45 border-[var(--signal)] ring-1 ring-[var(--signal-border)]"
                    : failedHere
                      ? "bg-[var(--status-danger-bg)]/45 border-[var(--status-danger-border)]"
                      : "bg-[var(--surface)] text-[var(--ink-muted)]"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                {done ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0 text-[var(--status-ok)]" aria-hidden="true" />
                ) : failedHere ? (
                  <XCircle className="w-4 h-4 shrink-0 text-[var(--status-danger)]" aria-hidden="true" />
                ) : active ? (
                  <Loader2 className="w-4 h-4 shrink-0 animate-spin text-[var(--signal)]" aria-hidden="true" />
                ) : (
                  <BrainCircuit className="w-4 h-4 shrink-0 text-[var(--ink-muted)]" aria-hidden="true" />
                )}
                <span
                  className={`text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded-full border font-semibold tabular-nums ${
                    done
                      ? "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border-[var(--status-ok-border)]"
                      : active
                        ? "bg-[var(--signal-soft)] text-[var(--signal)] border-[var(--signal-border)]"
                        : failedHere
                          ? "bg-[var(--status-danger-bg)] text-[var(--status-danger)] border-[var(--status-danger-border)]"
                          : "bg-[var(--surface-subtle)] text-[var(--ink-muted)] border-[var(--border)]"
                  }`}
                >
                  {stageStatusLabel}
                </span>
              </div>
              <div>
                <div
                  className={`text-xs font-semibold leading-snug ${
                    done || active || failedHere ? "text-[var(--ink)]" : "text-[var(--ink-muted)]"
                  }`}
                >
                  {label}
                </div>
                <div className="text-[11px] text-[var(--ink-muted)] mt-0.5">
                  {done
                    ? "Stage verified"
                    : failedHere
                      ? "Stopped with error"
                      : active
                        ? "Executing…"
                        : "Queued"}
                </div>
              </div>
            </Card>
          );
        })}
      </div>

      {/* Live Trace Events */}
      <Card>
        <CardHeader
          title={`Pipeline trace (${events.length} events)`}
          description={
            progress?.model_used ? `Model: ${progress.model_used}` : "Connecting to pipeline..."
          }
          action={
            <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={stayOnPage}
                onChange={(e) => setStayOnPage(e.target.checked)}
                className="accent-[var(--signal)] w-4 h-4"
              />
              Stay on trace page after completion
            </label>
          }
        />
        <div className="p-5 space-y-3">
          {events.length === 0 ? (
            <p className="text-xs text-[var(--ink-muted)]">Waiting for first pipeline event...</p>
          ) : (
            events.map((ev, idx) => (
              <div
                key={`${ev.timestamp}-${idx}`}
                className="rounded-[var(--radius-md)] border border-[var(--border)] p-3.5 text-xs space-y-1.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-semibold text-[var(--ink)]">{ev.title}</div>
                  <div className="flex items-center gap-2 font-mono text-[11px] tabular-nums">
                    {ev.duration_ms ? (
                      <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink-secondary)]">
                        {ev.duration_ms}ms
                      </span>
                    ) : null}
                    <span className="px-2 py-0.5 rounded-full bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink-muted)] uppercase font-medium">
                      {ev.status}
                    </span>
                  </div>
                </div>
                {ev.detail && <div className="text-[var(--ink-secondary)]">{ev.detail}</div>}
                {ev.thinking && (
                  <details className="pt-1">
                    <summary className="cursor-pointer text-[var(--signal)] font-medium">
                      View model reasoning
                    </summary>
                    <pre className="mt-2 p-2.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] whitespace-pre-wrap [overflow-wrap:anywhere] text-[11px] font-mono">
                      {ev.thinking}
                    </pre>
                  </details>
                )}
              </div>
            ))
          )}
          <div ref={traceEndRef} />
        </div>
      </Card>
    </AppShell>
  );
}
