"use client";

export function ScoreRing({
  value,
  label,
  sublabel,
  layout = "vertical",
  size = 64,
}: {
  value: number;
  label?: string;
  sublabel?: string;
  layout?: "vertical" | "horizontal";
  size?: number;
}) {
  const clamped = Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0));
  const stroke = 6;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  const strokeColor =
    clamped >= 80
      ? "var(--status-ok)"
      : clamped >= 65
        ? "var(--signal)"
        : "var(--status-warn)";

  const ring = (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--surface-subtle)"
          strokeWidth={stroke}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={strokeColor}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className="transition-[stroke-dashoffset] duration-300 ease-out"
        />
      </svg>
      <div className="absolute inset-0 flex items-center justify-center text-xs font-bold text-[var(--ink)] tabular-nums">
        {Math.round(clamped)}%
      </div>
    </div>
  );

  if (layout === "horizontal") {
    return (
      <div className="inline-flex items-center gap-3">
        {ring}
        {(label || sublabel) && (
          <div className="min-w-0">
            {label && <div className="text-xs font-semibold text-[var(--ink)] leading-tight">{label}</div>}
            {sublabel && <div className="text-[11px] text-[var(--ink-muted)] leading-snug mt-0.5">{sublabel}</div>}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="inline-flex flex-col items-center gap-1">
      {ring}
      {label && (
        <span className="text-[11px] font-medium text-[var(--ink-muted)]">{label}</span>
      )}
    </div>
  );
}
