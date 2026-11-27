"use client";

export function ForgeScoreBar({
  label,
  value,
  subtitle,
}: {
  label: string;
  value: number | null | undefined;
  subtitle?: string;
}) {
  const valid = typeof value === "number" && Number.isFinite(value);
  const clamped = valid ? Math.max(0, Math.min(100, value)) : 0;
  const tone =
    clamped >= 80
      ? "bg-[var(--status-ok)]"
      : clamped >= 65
        ? "bg-[var(--signal)]"
        : "bg-[var(--status-warn)]";

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs gap-2">
        <span className="font-medium text-[var(--ink-secondary)]">
          {label}
          {subtitle && (
            <span className="text-[var(--ink-muted)] font-normal ml-1">({subtitle})</span>
          )}
        </span>
        <span className="font-mono font-semibold text-[var(--ink)] tabular-nums">
          {valid ? `${clamped.toFixed(1)}%` : "N/A"}
        </span>
      </div>
      <div className="h-2 rounded-full bg-[var(--surface-subtle)] overflow-hidden">
        <div
          className={`h-full rounded-full transition-[width] duration-300 ${tone}`}
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  );
}
