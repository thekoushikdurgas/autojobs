"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, X } from "lucide-react";
import { getPaginationItems, type SortDirection } from "@/lib/table";
import { Button } from "@/components/ui/primitives";

export function IndeterminateCheckbox({
  checked,
  indeterminate = false,
  onChange,
  ariaLabel,
  disabled = false,
}: {
  checked: boolean;
  indeterminate?: boolean;
  onChange: () => void;
  ariaLabel: string;
  disabled?: boolean;
}) {
  const ref = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (ref.current) {
      ref.current.indeterminate = indeterminate && !checked;
    }
  }, [indeterminate, checked]);

  return (
    <input
      ref={ref}
      type="checkbox"
      checked={checked}
      disabled={disabled}
      onChange={onChange}
      aria-label={ariaLabel}
      className="w-4 h-4 rounded border-[var(--border-strong)] accent-[var(--signal)] cursor-pointer align-middle disabled:opacity-40 disabled:cursor-not-allowed"
    />
  );
}

export function SortIcon({ direction }: { direction: SortDirection | false | null }) {
  if (direction === "asc") {
    return <ArrowUp className="w-3.5 h-3.5 text-[var(--signal)] shrink-0" aria-hidden="true" />;
  }
  if (direction === "desc") {
    return <ArrowDown className="w-3.5 h-3.5 text-[var(--signal)] shrink-0" aria-hidden="true" />;
  }
  return (
    <ArrowUpDown
      className="w-3.5 h-3.5 text-[var(--ink-muted)]/70 group-hover:text-[var(--ink-secondary)] shrink-0 transition-colors duration-150"
      aria-hidden="true"
    />
  );
}

export function SortableTh({
  label,
  direction,
  onSort,
  align = "left",
  className = "",
}: {
  label: string;
  direction: SortDirection | false | null;
  onSort: () => void;
  align?: "left" | "right";
  className?: string;
}) {
  const ariaSort =
    direction === "asc" ? "ascending" : direction === "desc" ? "descending" : "none";

  return (
    <th
      scope="col"
      aria-sort={ariaSort}
      className={`px-3 py-2.5 font-medium whitespace-nowrap ${
        align === "right" ? "text-right" : "text-left"
      } ${className}`}
    >
      <button
        type="button"
        onClick={onSort}
        className={`group inline-flex items-center gap-1.5 cursor-pointer select-none rounded-[var(--radius-sm)] py-0.5 -my-0.5 transition-colors duration-150 ${
          direction
            ? "text-[var(--ink)] font-semibold"
            : "text-[var(--ink-secondary)] hover:text-[var(--ink)]"
        } ${align === "right" ? "flex-row-reverse" : ""}`}
      >
        <span>{label}</span>
        <SortIcon direction={direction} />
      </button>
    </th>
  );
}

export function SelectionActionBar({
  selectedCount,
  totalSelectableCount,
  onSelectAllTotal,
  onClear,
  children,
}: {
  selectedCount: number;
  totalSelectableCount?: number;
  onSelectAllTotal?: () => void;
  onClear: () => void;
  children?: ReactNode;
}) {
  if (selectedCount === 0) return null;

  return (
    <div
      role="region"
      aria-label="Bulk selection actions"
      className="px-4 py-2.5 bg-[var(--signal-soft)] border-b border-[var(--signal-border)] flex flex-wrap items-center justify-between gap-3 text-xs"
    >
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-semibold text-[var(--signal-hover)] tabular-nums">
          {selectedCount} {selectedCount === 1 ? "row" : "rows"} selected
        </span>
        {totalSelectableCount != null &&
          totalSelectableCount > selectedCount &&
          onSelectAllTotal && (
            <button
              type="button"
              onClick={onSelectAllTotal}
              className="font-medium text-[var(--signal)] hover:text-[var(--signal-hover)] underline underline-offset-2 cursor-pointer tabular-nums"
            >
              Select all {totalSelectableCount}
            </button>
          )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {children}
        <Button variant="ghost" size="sm" onClick={onClear} className="px-2 py-1 text-xs">
          <X className="w-3.5 h-3.5" />
          Clear
        </Button>
      </div>
    </div>
  );
}

export function Pagination({
  page,
  totalPages,
  summary,
  onPageChange,
  pageSize,
  pageSizeOptions = [10, 25, 50, 100],
  onPageSizeChange,
  className = "mt-4",
}: {
  page: number;
  totalPages: number;
  summary: ReactNode;
  onPageChange: (nextPage: number) => void;
  pageSize?: number;
  pageSizeOptions?: number[];
  onPageSizeChange?: (nextSize: number) => void;
  className?: string;
}) {
  if (totalPages <= 1 && !onPageSizeChange) return null;
  if (totalPages <= 0) return null;

  const items = getPaginationItems(page, totalPages);

  return (
    <nav
      aria-label="Pagination"
      className={`flex flex-wrap items-center justify-between gap-3 text-xs text-[var(--ink-muted)] tabular-nums ${className}`}
    >
      <div className="flex flex-wrap items-center gap-3">
        <span>{summary}</span>
        {onPageSizeChange && pageSize != null && (
          <label className="inline-flex items-center gap-1.5 text-[var(--ink-secondary)] leading-none">
            <span className="leading-none">Rows</span>
            <select
              aria-label="Rows per page"
              value={pageSize}
              onChange={(e) => onPageSizeChange(Number(e.target.value))}
              className="h-8 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface)] px-2 text-xs text-[var(--ink)] focus:outline-none focus:ring-2 focus:ring-[var(--signal)]/30"
            >
              {pageSizeOptions.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {totalPages > 1 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <Button
            variant="secondary"
            size="sm"
            disabled={page === 0}
            onClick={() => onPageChange(Math.max(0, page - 1))}
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            Previous
          </Button>

          <div className="flex items-center gap-1">
            {items.map((item, idx) =>
              item === "ellipsis" ? (
                <span
                  key={`ellipsis-${idx}`}
                  aria-hidden="true"
                  className="px-1.5 text-[var(--ink-muted)] select-none"
                >
                  …
                </span>
              ) : (
                <button
                  key={item}
                  type="button"
                  aria-label={`Page ${item + 1}`}
                  aria-current={item === page ? "page" : undefined}
                  onClick={() => onPageChange(item)}
                  className={`min-w-[34px] h-[34px] px-2 rounded-[var(--radius-sm)] text-xs font-medium tabular-nums transition-[background-color,color,border-color] duration-150 cursor-pointer ${
                    item === page
                      ? "bg-[var(--signal)] text-white border border-[var(--signal)] shadow-[var(--shadow-xs)]"
                      : "bg-[var(--surface)] text-[var(--ink-secondary)] border border-[var(--border)] hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)]"
                  }`}
                >
                  {item + 1}
                </button>
              )
            )}
          </div>

          <Button
            variant="secondary"
            size="sm"
            disabled={page + 1 >= totalPages}
            onClick={() => onPageChange(Math.min(totalPages - 1, page + 1))}
          >
            Next
            <ChevronRight className="w-3.5 h-3.5" />
          </Button>
        </div>
      )}
    </nav>
  );
}
