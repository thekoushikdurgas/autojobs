export function formatIST(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
    timeStyle: "short",
  }).format(d);
}

export function scoreTier(score: number | null | undefined): {
  label: string;
  classes: string;
} {
  if (score === null || score === undefined) {
    return {
      label: "Unscored",
      classes:
        "bg-[var(--surface-subtle)] text-[var(--ink-secondary)] border border-[var(--border)]",
    };
  }
  if (score >= 80) {
    return {
      label: `${score.toFixed(1)}% · Excellent`,
      classes:
        "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border border-[var(--status-ok-border)]",
    };
  }
  if (score >= 65) {
    return {
      label: `${score.toFixed(1)}% · Good`,
      classes:
        "bg-[var(--signal-soft)] text-[var(--signal-hover)] border border-[var(--signal-border)]",
    };
  }
  return {
    label: `${score.toFixed(1)}% · Low`,
    classes:
      "bg-[var(--status-warn-bg)] text-[var(--status-warn)] border border-[var(--status-warn-border)]",
  };
}
