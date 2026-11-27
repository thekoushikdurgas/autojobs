export type SortDirection = "asc" | "desc";

export interface SortState<K extends string = string> {
  key: K;
  direction: SortDirection;
}

export function toggleSort<K extends string>(
  current: SortState<K> | null,
  key: K
): SortState<K> | null {
  if (!current || current.key !== key) {
    return { key, direction: "asc" };
  }
  if (current.direction === "asc") {
    return { key, direction: "desc" };
  }
  return null;
}

function isIsoDateString(val: string): boolean {
  return /^\d{4}-\d{2}-\d{2}(?:[T\s]\d{2}:\d{2})/.test(val);
}

export function compareValues(
  a: unknown,
  b: unknown,
  direction: SortDirection = "asc"
): number {
  const aEmpty = a === null || a === undefined || a === "";
  const bEmpty = b === null || b === undefined || b === "";

  // Always keep empty/null values at the bottom regardless of sort direction
  if (aEmpty && bEmpty) return 0;
  if (aEmpty) return 1;
  if (bEmpty) return -1;

  let cmp = 0;

  if (typeof a === "number" && typeof b === "number") {
    cmp = a - b;
  } else if (typeof a === "boolean" && typeof b === "boolean") {
    cmp = Number(a) - Number(b);
  } else if (typeof a === "string" && typeof b === "string") {
    if (isIsoDateString(a) && isIsoDateString(b)) {
      const ta = Date.parse(a);
      const tb = Date.parse(b);
      if (!Number.isNaN(ta) && !Number.isNaN(tb)) {
        cmp = ta - tb;
      } else {
        cmp = a.localeCompare(b, undefined, { sensitivity: "base", numeric: true });
      }
    } else {
      cmp = a.localeCompare(b, undefined, { sensitivity: "base", numeric: true });
    }
  } else {
    cmp = String(a).localeCompare(String(b), undefined, {
      sensitivity: "base",
      numeric: true,
    });
  }

  return direction === "asc" ? cmp : -cmp;
}

export function sortRows<T, K extends string>(
  rows: readonly T[],
  sort: SortState<K> | null,
  accessors: Record<K, (row: T) => unknown>
): T[] {
  if (!sort) return [...rows];
  const getter = accessors[sort.key];
  if (!getter) return [...rows];
  return [...rows].sort((a, b) => compareValues(getter(a), getter(b), sort.direction));
}

export function computeSelectionState<ID extends string | number>(
  visibleIds: readonly ID[],
  selectedIds: ReadonlySet<ID>
): {
  allSelected: boolean;
  someSelected: boolean;
  selectedVisibleCount: number;
} {
  if (visibleIds.length === 0) {
    return { allSelected: false, someSelected: false, selectedVisibleCount: 0 };
  }
  let count = 0;
  for (const id of visibleIds) {
    if (selectedIds.has(id)) count += 1;
  }
  return {
    allSelected: count === visibleIds.length,
    someSelected: count > 0 && count < visibleIds.length,
    selectedVisibleCount: count,
  };
}

export function toggleRowSelection<ID extends string | number>(
  selectedIds: ReadonlySet<ID>,
  id: ID
): Set<ID> {
  const next = new Set(selectedIds);
  if (next.has(id)) {
    next.delete(id);
  } else {
    next.add(id);
  }
  return next;
}

export function toggleAllVisibleSelection<ID extends string | number>(
  selectedIds: ReadonlySet<ID>,
  visibleIds: readonly ID[]
): Set<ID> {
  const { allSelected } = computeSelectionState(visibleIds, selectedIds);
  const next = new Set(selectedIds);
  if (allSelected) {
    for (const id of visibleIds) next.delete(id);
  } else {
    for (const id of visibleIds) next.add(id);
  }
  return next;
}

function escapeCsvCell(value: string | number | boolean | null | undefined): string {
  if (value === null || value === undefined) return "";
  const str = String(value);
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export function buildCsv(
  headers: readonly string[],
  rows: readonly (readonly (string | number | boolean | null | undefined)[])[]
): string {
  const lines = [
    headers.map(escapeCsvCell).join(","),
    ...rows.map((row) => row.map(escapeCsvCell).join(",")),
  ];
  return lines.join("\r\n");
}

export function downloadCsv(
  filename: string,
  headers: readonly string[],
  rows: readonly (readonly (string | number | boolean | null | undefined)[])[]
): void {
  const csv = buildCsv(headers, rows);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export type PaginationItem = number | "ellipsis";

/**
 * Compute 0-indexed page numbers and ellipsis markers for a pagination bar.
 * Always shows first page, last page, current page, and +/- 1 sibling around current.
 */
export function getPaginationItems(
  currentPage: number,
  totalPages: number
): PaginationItem[] {
  if (totalPages <= 1) return [0];
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, i) => i);
  }

  const clamped = Math.max(0, Math.min(currentPage, totalPages - 1));
  const pages = new Set<number>([0, totalPages - 1, clamped]);

  if (clamped <= 2) {
    pages.add(1);
    pages.add(2);
    pages.add(3);
  } else if (clamped >= totalPages - 3) {
    pages.add(totalPages - 2);
    pages.add(totalPages - 3);
    pages.add(totalPages - 4);
  } else {
    pages.add(clamped - 1);
    pages.add(clamped + 1);
  }

  const sorted = Array.from(pages)
    .filter((p) => p >= 0 && p < totalPages)
    .sort((a, b) => a - b);

  const items: PaginationItem[] = [];
  for (let i = 0; i < sorted.length; i += 1) {
    if (i > 0 && sorted[i] - sorted[i - 1] > 1) {
      items.push("ellipsis");
    }
    items.push(sorted[i]);
  }
  return items;
}
