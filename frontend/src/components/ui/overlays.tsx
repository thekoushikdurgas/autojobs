"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { AlertTriangle, X } from "lucide-react";
import { Button } from "@/components/ui/primitives";

function useOverlayFocus(open: boolean, onClose: () => void) {
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const prevActive = document.activeElement as HTMLElement | null;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const focusTimer = window.setTimeout(() => {
      const panel = panelRef.current;
      if (!panel) return;
      const firstFocusable = panel.querySelector<HTMLElement>(
        'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      );
      (firstFocusable ?? panel).focus();
    }, 0);

    function onKeyDown(e: globalThis.KeyboardEvent) {
      if (e.key === "Escape") {
        e.stopPropagation();
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);

    return () => {
      window.clearTimeout(focusTimer);
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
      prevActive?.focus?.();
    };
  }, [open, onClose]);

  return panelRef;
}

export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  maxWidth = "max-w-lg",
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: ReactNode;
  maxWidth?: string;
}) {
  const titleId = useId();
  const descId = useId();
  const panelRef = useOverlayFocus(open, onClose);

  if (!open) return null;

  return (
    <div
      className="overlay-backdrop fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/35 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      aria-describedby={description ? descId : undefined}
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={panelRef}
        tabIndex={-1}
        className={`dialog-panel w-full ${maxWidth} max-h-[90dvh] flex flex-col bg-[var(--surface)] rounded-[var(--radius-lg)] shadow-[var(--shadow-elevated)] outline-none overflow-hidden`}
      >
        <div className="px-5 py-4 border-b border-[var(--border)] flex items-start justify-between gap-3 shrink-0">
          <div className="min-w-0">
            <h2 id={titleId} className="text-base font-semibold text-[var(--ink)]">
              {title}
            </h2>
            {description && (
              <p id={descId} className="text-xs text-[var(--ink-muted)] mt-1">
                {description}
              </p>
            )}
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onClose}
            aria-label={`Close ${title}`}
            className="px-2 -mr-1 -mt-1 shrink-0"
          >
            <X className="w-4 h-4" />
          </Button>
        </div>
        <div className="p-5 overflow-y-auto">{children}</div>
      </div>
    </div>
  );
}

export function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  tone = "danger",
  busy = false,
}: {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void | Promise<void>;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "danger" | "primary";
  busy?: boolean;
}) {
  return (
    <Dialog open={open} onClose={onClose} title={title} maxWidth="max-w-md">
      <div className="space-y-5">
        <div className="flex items-start gap-3">
          {tone === "danger" && (
            <span
              className="w-9 h-9 rounded-[var(--radius-md)] bg-[var(--status-danger-bg)] text-[var(--status-danger)] border border-[var(--status-danger-border)] flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              <AlertTriangle className="w-4 h-4" />
            </span>
          )}
          <p className="text-sm text-[var(--ink-secondary)] leading-relaxed">
            {description}
          </p>
        </div>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" size="sm" onClick={onClose} disabled={busy}>
            {cancelLabel}
          </Button>
          <Button
            type="button"
            variant={tone === "danger" ? "danger" : "primary"}
            size="sm"
            disabled={busy}
            onClick={() => void onConfirm()}
          >
            {busy ? "Working..." : confirmLabel}
          </Button>
        </div>
      </div>
    </Dialog>
  );
}

export function Drawer({
  open,
  onClose,
  title,
  description,
  side = "right",
  maxWidth = "max-w-2xl",
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  side?: "left" | "right";
  maxWidth?: string;
  children: ReactNode;
}) {
  const titleId = useId();
  const descId = useId();
  const panelRef = useOverlayFocus(open, onClose);

  if (!open) return null;

  return (
    <div
      className={`overlay-backdrop fixed inset-0 z-50 flex bg-black/35 backdrop-blur-[2px] ${
        side === "right" ? "justify-end" : "justify-start"
      }`}
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      aria-describedby={description ? descId : undefined}
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={panelRef}
        tabIndex={-1}
        className={`${
          side === "right" ? "drawer-panel-right border-l" : "drawer-panel-left border-r"
        } w-full ${maxWidth} bg-[var(--surface)] border-[var(--border)] h-full flex flex-col shadow-[var(--shadow-elevated)] outline-none`}
      >
        <div className="px-5 py-4 border-b border-[var(--border)] flex items-start justify-between gap-3 shrink-0">
          <div className="min-w-0">
            <h2 id={titleId} className="text-base font-semibold text-[var(--ink)]">
              {title}
            </h2>
            {description && (
              <p id={descId} className="text-xs text-[var(--ink-muted)] mt-0.5">
                {description}
              </p>
            )}
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onClose}
            aria-label={`Close ${title}`}
            className="px-2 shrink-0"
          >
            <X className="w-4 h-4" />
          </Button>
        </div>
        <div className="flex-1 overflow-y-auto">{children}</div>
      </div>
    </div>
  );
}

export interface SegmentedTabOption<T extends string> {
  value: T;
  label: string;
  tone?: "default" | "danger";
}

export function SegmentedTabs<T extends string>({
  ariaLabel,
  value,
  options,
  onChange,
  className = "",
}: {
  ariaLabel: string;
  value: T;
  options: readonly SegmentedTabOption<T>[];
  onChange: (next: T) => void;
  className?: string;
}) {
  const refs = useRef<Array<HTMLButtonElement | null>>([]);

  function handleKeyDown(e: KeyboardEvent<HTMLButtonElement>, idx: number) {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft" && e.key !== "Home" && e.key !== "End") {
      return;
    }
    e.preventDefault();
    let nextIdx = idx;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % options.length;
    else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + options.length) % options.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = options.length - 1;
    const nextOption = options[nextIdx];
    if (nextOption) {
      onChange(nextOption.value);
      refs.current[nextIdx]?.focus();
    }
  }

  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={`inline-flex flex-wrap rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-0.5 text-xs font-medium ${className}`}
    >
      {options.map((opt, idx) => {
        const active = value === opt.value;
        const isDanger = opt.tone === "danger";
        return (
          <button
            key={opt.value}
            ref={(el) => {
              refs.current[idx] = el;
            }}
            role="tab"
            type="button"
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onChange(opt.value)}
            onKeyDown={(e) => handleKeyDown(e, idx)}
            className={`min-h-[30px] px-3 py-1 rounded-[var(--radius-sm)] cursor-pointer tabular-nums transition-[background-color,color,box-shadow] duration-150 ease-[var(--ease-out)] ${
              active
                ? isDanger
                  ? "bg-[var(--status-danger)] text-white shadow-[var(--shadow-xs)]"
                  : "bg-[var(--surface)] text-[var(--ink)] shadow-[var(--shadow-xs)] font-semibold"
                : isDanger
                  ? "text-[var(--status-danger)] hover:bg-[var(--status-danger-bg)]"
                  : "text-[var(--ink-secondary)] hover:text-[var(--ink)]"
            }`}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}

export function ErrorDetailButton({
  error,
  title = "Error details",
}: {
  error: string | null | undefined;
  title?: string;
}) {
  const [open, setOpen] = useState(false);

  if (!error) {
    return <span className="text-[var(--ink-muted)]">—</span>;
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        title={error}
        className="text-left text-xs text-[var(--status-danger)] hover:underline max-w-[240px] truncate block cursor-pointer"
      >
        {error}
      </button>
      <Dialog open={open} onClose={() => setOpen(false)} title={title} maxWidth="max-w-xl">
        <pre className="text-xs font-mono whitespace-pre-wrap break-words bg-[var(--status-danger-bg)] text-[var(--status-danger)] border border-[var(--status-danger-border)] rounded-[var(--radius-md)] p-3.5 max-h-80 overflow-y-auto">
          {error}
        </pre>
      </Dialog>
    </>
  );
}
