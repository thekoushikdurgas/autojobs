import type {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
type ButtonSize = "sm" | "md";

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--signal)] hover:bg-[var(--signal-hover)] text-white border border-transparent shadow-[var(--shadow-xs)]",
  secondary:
    "bg-[var(--surface)] hover:bg-[var(--surface-subtle)] text-[var(--ink)] border border-[var(--border-strong)] shadow-[var(--shadow-xs)]",
  ghost:
    "bg-transparent hover:bg-[var(--surface-subtle)] text-[var(--ink-secondary)] hover:text-[var(--ink)] border border-transparent",
  danger:
    "bg-[var(--status-danger-bg)] hover:bg-[#fee2e2] text-[var(--status-danger)] border border-[var(--status-danger-border)]",
};

const BUTTON_SIZES: Record<ButtonSize, string> = {
  sm: "min-h-[34px] px-3 py-1.5 text-xs rounded-[var(--radius-sm)] gap-1.5",
  md: "min-h-[38px] px-3.5 py-2 text-sm rounded-[var(--radius-md)] gap-2",
};

export function buttonClasses(
  variant: ButtonVariant = "secondary",
  size: ButtonSize = "md"
): string {
  return [
    "inline-flex items-center justify-center font-medium cursor-pointer select-none whitespace-nowrap",
    "transition-[background-color,border-color,color,transform] duration-150 ease-[var(--ease-out)]",
    "active:scale-[0.97] disabled:opacity-50 disabled:pointer-events-none",
    BUTTON_VARIANTS[variant],
    BUTTON_SIZES[size],
  ].join(" ");
}

export function Button({
  variant = "secondary",
  size = "md",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
}) {
  return (
    <button
      {...props}
      className={`${buttonClasses(variant, size)} ${className}`}
    />
  );
}

export function Card({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`bg-[var(--surface)] rounded-[var(--radius-lg)] shadow-[var(--shadow-card)] ${className}`}
    >
      {children}
    </section>
  );
}

export function CardHeader({
  title,
  description,
  action,
  className = "",
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`px-5 py-4 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-3 ${className}`}
    >
      <div className="min-w-0">
        <h2 className="text-[15px] font-semibold text-[var(--ink)]">{title}</h2>
        {description && (
          <p className="text-xs text-[var(--ink-muted)] mt-0.5">{description}</p>
        )}
      </div>
      {action && <div className="shrink-0 flex items-center gap-2">{action}</div>}
    </div>
  );
}

export function FieldLabel({
  children,
  htmlFor,
  className = "",
}: {
  children: ReactNode;
  htmlFor?: string;
  className?: string;
}) {
  return (
    <label
      htmlFor={htmlFor}
      className={`block text-xs font-medium text-[var(--ink-secondary)] mb-1.5 ${className}`}
    >
      {children}
    </label>
  );
}

const CONTROL_BASE =
  "rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--control-bg)] text-sm text-[var(--ink)] placeholder:text-[var(--ink-muted)] transition-[border-color,box-shadow,background-color] duration-150 focus:bg-[var(--surface)] focus:border-[var(--signal)] focus:outline-none focus:ring-2 focus:ring-[var(--signal)]/15";

function controlClasses(className: string) {
  const width = /\bw-/.test(className) ? "" : "w-full";
  const padX = /\bpx-/.test(className) ? "" : "px-3";
  const padY = /\bpy-/.test(className) ? "" : "py-2";
  return `${width} ${CONTROL_BASE} ${padX} ${padY} ${className}`.trim();
}

export function Input({
  className = "",
  ...props
}: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={controlClasses(className)} />;
}

export function Select({
  className = "",
  ...props
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={controlClasses(className)} />;
}

export function Textarea({
  className = "",
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={controlClasses(className)} />;
}

type BannerTone = "ok" | "warn" | "danger" | "info";

const BANNER_TONES: Record<BannerTone, string> = {
  ok: "bg-[var(--status-ok-bg)] border-[var(--status-ok-border)] text-[var(--status-ok)]",
  warn: "bg-[var(--status-warn-bg)] border-[var(--status-warn-border)] text-[var(--status-warn)]",
  danger:
    "bg-[var(--status-danger-bg)] border-[var(--status-danger-border)] text-[var(--status-danger)]",
  info: "bg-[var(--signal-soft)] border-[var(--signal-border)] text-[var(--signal-hover)]",
};

export function StatusBanner({
  tone = "info",
  children,
  className = "",
  id,
}: {
  tone?: BannerTone;
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <div
      id={id}
      role={tone === "danger" ? "alert" : "status"}
      aria-live="polite"
      className={`rounded-[var(--radius-md)] border px-4 py-3 text-sm ${BANNER_TONES[tone]} ${className}`}
    >
      {children}
    </div>
  );
}

export function StatusPill({
  status,
  label,
}: {
  status: string;
  label?: string;
}) {
  const normalized = status.toLowerCase();
  let tone =
    "bg-[var(--surface-subtle)] text-[var(--ink-secondary)] border-[var(--border)]";
  let dot = "bg-[var(--ink-muted)]";

  if (["success", "active", "sent", "open", "online"].includes(normalized)) {
    tone =
      "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border-[var(--status-ok-border)]";
    dot = "bg-[var(--status-ok)]";
  } else if (["failed", "dead", "error", "offline"].includes(normalized)) {
    tone =
      "bg-[var(--status-danger-bg)] text-[var(--status-danger)] border-[var(--status-danger-border)]";
    dot = "bg-[var(--status-danger)]";
  } else if (["running", "processing", "pending"].includes(normalized)) {
    tone =
      "bg-[var(--status-info-bg)] text-[var(--status-info)] border-[var(--status-info-border)]";
    dot = "bg-[var(--status-info)]";
  } else if (["paused", "closed", "warn"].includes(normalized)) {
    tone =
      "bg-[var(--surface-subtle)] text-[var(--ink-secondary)] border-[var(--border)]";
    dot = "bg-[var(--ink-muted)]";
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-xs font-medium capitalize whitespace-nowrap shrink-0 ${tone}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${dot}`} aria-hidden="true" />
      {label || status}
    </span>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="py-12 px-6 text-center">
      <p className="text-sm font-medium text-[var(--ink)]">{title}</p>
      {description && (
        <p className="text-xs text-[var(--ink-muted)] mt-1 max-w-md mx-auto">
          {description}
        </p>
      )}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={`animate-pulse rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] ${className}`}
    />
  );
}

export function TableSkeleton({
  rows = 5,
  cols = 5,
}: {
  rows?: number;
  cols?: number;
}) {
  return (
    <>
      {Array.from({ length: rows }).map((_, rIdx) => (
        <tr key={rIdx}>
          {Array.from({ length: cols }).map((__, cIdx) => (
            <td key={cIdx} className="px-4 py-3.5">
              <Skeleton className={`h-4 ${cIdx === 0 ? "w-40" : "w-24"}`} />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}
