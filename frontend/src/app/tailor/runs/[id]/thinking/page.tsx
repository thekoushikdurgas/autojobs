"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, BrainCircuit, CheckCircle2, Clock, XCircle } from "lucide-react";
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

  useEffect(() => {
    const startMs = Date.now();
    const timer = window.setInterval(() => {
      setElapsedSec(Math.floor((Date.now() - startMs) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, []);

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
  const isCompleted = progress?.status === "completed";
  const isFailed = progress?.status === "failed";

  return (
    <AppShell
      title="Tailoring in progress"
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
          return (
            <Card
              key={label}
              className={`p-4 flex items-center gap-2.5 text-xs font-medium ${
                done
                  ? "border-[var(--status-ok-border)] bg-[var(--status-ok-bg)] text-[var(--status-ok)]"
                  : active
                    ? "border-[var(--signal-border)] bg-[var(--signal-soft)] text-[var(--signal)]"
                    : "text-[var(--ink-muted)]"
              }`}
            >
              {done ? (
                <CheckCircle2 className="w-4 h-4 shrink-0" />
              ) : isFailed && currentStage === stageNum ? (
                <XCircle className="w-4 h-4 shrink-0 text-[var(--status-danger)]" />
              ) : (
                <BrainCircuit className="w-4 h-4 shrink-0" />
              )}
              <span>{label}</span>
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
            <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] cursor-pointer">
              <input
                type="checkbox"
                checked={stayOnPage}
                onChange={(e) => setStayOnPage(e.target.checked)}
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
                  <div className="flex items-center gap-2 font-mono text-[11px] text-[var(--ink-muted)]">
                    {ev.duration_ms ? <span>{ev.duration_ms}ms</span> : null}
                    <span className="uppercase">{ev.status}</span>
                  </div>
                </div>
                {ev.detail && <div className="text-[var(--ink-secondary)]">{ev.detail}</div>}
                {ev.thinking && (
                  <details className="pt-1">
                    <summary className="cursor-pointer text-[var(--signal)] font-medium">
                      View model reasoning
                    </summary>
                    <pre className="mt-2 p-2.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] whitespace-pre-wrap text-[11px] font-mono">
                      {ev.thinking}
                    </pre>
                  </details>
                )}
              </div>
            ))
          )}
        </div>
      </Card>
    </AppShell>
  );
}
