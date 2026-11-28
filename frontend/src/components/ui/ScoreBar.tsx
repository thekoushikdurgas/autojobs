"use client";

export function ScoreBar({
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
  const ratio = clamped / 100;
  const tone =
    clamped >= 80
      ? "bg-[var(--status-ok)]"
      : clamped >= 65
        ? "bg-[var(--signal)]"
        : "bg-[var(--status-warn)]";

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs gap-2">
        <span className="font-medium text-[var(--ink-secondary)] min-w-0 truncate">
          {label}
          {subtitle && (
            <span className="text-[var(--ink-muted)] font-normal ml-1">({subtitle})</span>
          )}
        </span>
        <span className="font-mono font-semibold text-[var(--ink)] tabular-nums shrink-0">
          {valid ? `${clamped.toFixed(1)}%` : "N/A"}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={valid ? Math.round(clamped) : undefined}
        className="h-2 rounded-full bg-[var(--surface-subtle)] overflow-hidden"
      >
        <div
          className={`h-full w-full origin-left rounded-full transition-transform duration-300 ease-[var(--ease-out)] ${tone}`}
          style={{ transform: `scaleX(${ratio})` }}
        />
      </div>
    </div>
  );
}
