import { scoreTier } from "@/lib/format";

export function ScoreBadge({ score }: { score: number | null | undefined }) {
  const { label, classes } = scoreTier(score);
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold tabular-nums whitespace-nowrap ${classes}`}
    >
      {label}
    </span>
  );
}

export function EligibilityBadge({ status }: { status: string }) {
  const map: Record<string, { badge: string; dot: string }> = {
    eligible: {
      badge:
        "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border-[var(--status-ok-border)]",
      dot: "bg-[var(--status-ok)]",
    },
    ineligible: {
      badge:
        "bg-[var(--surface-subtle)] text-[var(--ink-secondary)] border-[var(--border)]",
      dot: "bg-[var(--ink-muted)]",
    },
    needs_review: {
      badge:
        "bg-[var(--status-warn-bg)] text-[var(--status-warn)] border-[var(--status-warn-border)]",
      dot: "bg-[var(--status-warn)]",
    },
    pending: {
      badge:
        "bg-[var(--status-info-bg)] text-[var(--status-info)] border-[var(--status-info-border)]",
      dot: "bg-[var(--status-info)]",
    },
  };
  const style = map[status] || map.ineligible;

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md border text-xs font-medium capitalize whitespace-nowrap ${style.badge}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${style.dot}`} aria-hidden="true" />
      {status.replace("_", " ")}
    </span>
  );
}
