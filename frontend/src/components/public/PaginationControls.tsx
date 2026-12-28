"use client";

import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { buttonClasses } from "@/components/ui/primitives";

export function PaginationControls({
  total,
  limit,
  page,
  buildHref,
}: {
  total: number;
  limit: number;
  page: number;
  buildHref: (targetPage: number) => string;
}) {
  const totalPages = Math.max(1, Math.ceil(total / limit));
  if (totalPages <= 1) return null;

  const start = (page - 1) * limit + 1;
  const end = Math.min(total, page * limit);

  return (
    <nav
      aria-label="Pagination"
      className="mt-8 pt-5 border-t border-[var(--border)] flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-[var(--ink-secondary)]"
    >
      <div className="tabular-nums">
        Showing <span className="font-semibold text-[var(--ink)]">{start.toLocaleString()}</span>–
        <span className="font-semibold text-[var(--ink)]">{end.toLocaleString()}</span> of{" "}
        <span className="font-semibold text-[var(--ink)]">{total.toLocaleString()}</span> (Page{" "}
        {page} of {totalPages.toLocaleString()})
      </div>
      <div className="flex items-center gap-2">
        {page > 1 ? (
          <Link href={buildHref(page - 1)} className={buttonClasses("secondary", "sm")}>
            <ChevronLeft className="w-3.5 h-3.5" />
            Previous
          </Link>
        ) : (
          <span
            aria-disabled="true"
            className={`${buttonClasses("secondary", "sm")} opacity-45 pointer-events-none`}
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            Previous
          </span>
        )}
        {page < totalPages ? (
          <Link href={buildHref(page + 1)} className={buttonClasses("secondary", "sm")}>
            Next
            <ChevronRight className="w-3.5 h-3.5" />
          </Link>
        ) : (
          <span
            aria-disabled="true"
            className={`${buttonClasses("secondary", "sm")} opacity-45 pointer-events-none`}
          >
            Next
            <ChevronRight className="w-3.5 h-3.5" />
          </span>
        )}
      </div>
    </nav>
  );
}
