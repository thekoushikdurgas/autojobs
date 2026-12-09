"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useRef } from "react";
import { Card, Skeleton } from "@/components/ui/primitives";

export interface OutreachTabItem<K extends string> {
  key: K;
  label: string;
}

/** Single-row accessible view switcher with ArrowLeft/Right/Home/End keyboard navigation and bottom shape indicator. */
export function OutreachTabs<K extends string>({
  items,
  activeKey,
  onChange,
  ariaLabel = "View options",
}: {
  items: ReadonlyArray<OutreachTabItem<K>>;
  activeKey: K;
  onChange: (key: K) => void;
  ariaLabel?: string;
}) {
  const listRef = useRef<HTMLDivElement | null>(null);

  function handleKeyDown(e: React.KeyboardEvent<HTMLButtonElement>, idx: number) {
    let nextIdx: number | null = null;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % items.length;
    else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + items.length) % items.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = items.length - 1;
    if (nextIdx === null) return;
    e.preventDefault();
    const btns = listRef.current?.querySelectorAll<HTMLButtonElement>("button[data-tab-btn]");
    btns?.[nextIdx]?.focus();
  }

  return (
    <div
      ref={listRef}
      role="group"
      aria-label={ariaLabel}
      className="inline-flex max-w-full overflow-x-auto items-center gap-1 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)]/75 p-1"
    >
      {items.map((item, idx) => {
        const selected = item.key === activeKey;
        return (
          <button
            key={item.key}
            data-tab-btn
            type="button"
            aria-pressed={selected}
            onClick={() => onChange(item.key)}
            onKeyDown={(e) => handleKeyDown(e, idx)}
            className={`relative shrink-0 whitespace-nowrap rounded-[var(--radius-sm)] px-3 py-1.5 text-xs font-medium transition-[background-color,color,box-shadow,transform] duration-150 ease-[var(--ease-out)] active:scale-[0.98] ${
              selected
                ? "bg-[var(--surface)] text-[var(--ink)] shadow-[var(--shadow-xs)] after:content-[''] after:absolute after:inset-x-2.5 after:bottom-0 after:border-b-2 after:border-[var(--signal)]"
                : "text-[var(--ink-secondary)] hover:text-[var(--ink)] hover:bg-[var(--surface)]/50"
            }`}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}

export interface SignalMetricItem {
  label: string;
  value: ReactNode;
  hint?: string;
  icon?: ReactNode;
  tone?: "default" | "signal" | "ok" | "warn";
  href?: string;
}

const VALUE_TONE_CLASSES: Record<NonNullable<SignalMetricItem["tone"]>, string> = {
  default: "text-[var(--ink)]",
  signal: "text-[var(--signal)]",
  ok: "text-[var(--status-ok)]",
  warn: "text-[var(--status-warn)]",
};

/** Unified metric strip matching Autojobs' calm Overview workbench surface instead of separate floating KPI boxes. */
export function OutreachSignalStrip({
  headerLeft,
  headerRight,
  metrics,
  loading,
}: {
  headerLeft: ReactNode;
  headerRight?: ReactNode;
  metrics: SignalMetricItem[];
  loading: boolean;
}) {
  const colsClass =
    metrics.length === 5
      ? "grid-cols-2 sm:grid-cols-3 lg:grid-cols-5"
      : "grid-cols-2 sm:grid-cols-3 lg:grid-cols-6";

  return (
    <Card className="mb-6 overflow-hidden">
      <div className="px-5 py-3 border-b border-[var(--border)] bg-[var(--surface-subtle)]/55 flex flex-wrap items-center justify-between gap-3">
        {loading ? <Skeleton className="h-5 w-72" /> : <div className="flex flex-wrap items-center gap-2.5 text-xs min-w-0">{headerLeft}</div>}
        {headerRight && (
          <div className="text-[11px] font-mono text-[var(--ink-muted)] tabular-nums shrink-0">
            {headerRight}
          </div>
        )}
      </div>

      <div className={`grid ${colsClass} divide-y sm:divide-y-0 sm:divide-x divide-[var(--border)]`}>
        {loading
          ? Array.from({ length: metrics.length }).map((_, idx) => (
              <div key={idx} className="p-4 sm:p-5">
                <Skeleton className="h-3 w-20 mb-2.5" />
                <Skeleton className="h-7 w-14 mb-1.5" />
                <Skeleton className="h-2.5 w-24" />
              </div>
            ))
          : metrics.map((m) => {
              const inner = (
                <>
                  <div className="flex items-center justify-between gap-2 text-xs text-[var(--ink-muted)]">
                    <span className="truncate">{m.label}</span>
                    {m.icon && <span className="shrink-0" aria-hidden="true">{m.icon}</span>}
                  </div>
                  <div
                    className={`mt-1.5 text-2xl font-semibold tracking-tight tabular-nums ${
                      VALUE_TONE_CLASSES[m.tone || "default"]
                    }`}
                  >
                    {m.value}
                  </div>
                  {m.hint && (
                    <div className="mt-0.5 text-[11px] text-[var(--ink-muted)] truncate tabular-nums">
                      {m.hint}
                    </div>
                  )}
                </>
              );

              if (m.href) {
                return (
                  <Link
                    key={m.label}
                    href={m.href}
                    className="p-4 sm:p-5 hover:bg-[var(--surface-subtle)]/50 transition-colors duration-150 block min-w-0"
                  >
                    {inner}
                  </Link>
                );
              }
              return (
                <div key={m.label} className="p-4 sm:p-5 min-w-0">
                  {inner}
                </div>
              );
            })}
      </div>
    </Card>
  );
}

/** Compact calm quota / progress meter with semantic fill. */
export function QuotaMeter({
  used,
  limit,
  label,
}: {
  used: number;
  limit: number;
  label?: string;
}) {
  const safeLimit = Math.max(1, limit);
  const pct = Math.min(100, Math.round((used / safeLimit) * 100));
  const fillClass =
    pct >= 95
      ? "bg-[var(--status-danger)]"
      : pct >= 80
        ? "bg-[var(--status-warn)]"
        : "bg-[var(--signal)]";

  return (
    <div className="space-y-1 min-w-[110px]">
      <div className="flex items-center justify-between gap-2 text-[11px] font-mono tabular-nums text-[var(--ink-secondary)]">
        <span>{label || `${used} / ${limit}`}</span>
        <span className="text-[var(--ink-muted)]">{pct}%</span>
      </div>
      <div
        role="progressbar"
        aria-valuenow={used}
        aria-valuemin={0}
        aria-valuemax={safeLimit}
        className="h-1.5 w-full rounded-full bg-[var(--surface-subtle)] overflow-hidden"
      >
        <div
          className={`h-full rounded-full transition-[width] duration-200 ease-[var(--ease-out)] ${fillClass}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
