import { describe, expect, it } from "vitest";
import {
  buildCsv,
  compareValues,
  computeSelectionState,
  getPaginationItems,
  sortRows,
  toggleAllVisibleSelection,
  toggleRowSelection,
  toggleSort,
} from "./table";

describe("toggleSort", () => {
  it("cycles none -> asc -> desc -> none for the same key and resets to asc on key switch", () => {
    expect(toggleSort(null, "name")).toEqual({ key: "name", direction: "asc" });
    expect(toggleSort({ key: "name", direction: "asc" }, "name")).toEqual({
      key: "name",
      direction: "desc",
    });
    expect(toggleSort({ key: "name", direction: "desc" }, "name")).toBeNull();
    expect(toggleSort({ key: "name", direction: "desc" }, "score")).toEqual({
      key: "score",
      direction: "asc",
    });
  });
});

describe("compareValues & sortRows", () => {
  it("sorts numbers, ISO dates, strings, and keeps nulls at the bottom", () => {
    const items = [
      { id: 1, name: "beta", score: null as number | null, date: "2026-11-27T08:00:00Z" },
      { id: 2, name: "Alpha", score: 82.5, date: "2026-11-27T10:00:00Z" },
      { id: 3, name: "gamma", score: 65.0, date: "2026-11-26T12:00:00Z" },
    ];
    const accessors = {
      name: (r: (typeof items)[number]) => r.name,
      score: (r: (typeof items)[number]) => r.score,
      date: (r: (typeof items)[number]) => r.date,
    };

    expect(sortRows(items, { key: "name", direction: "asc" }, accessors).map((r) => r.id)).toEqual([
      2, 1, 3,
    ]);
    expect(
      sortRows(items, { key: "score", direction: "desc" }, accessors).map((r) => r.id)
    ).toEqual([2, 3, 1]);
    expect(sortRows(items, { key: "score", direction: "asc" }, accessors).map((r) => r.id)).toEqual(
      [3, 2, 1]
    );
    expect(sortRows(items, { key: "date", direction: "asc" }, accessors).map((r) => r.id)).toEqual([
      3, 1, 2,
    ]);
    expect(compareValues(null, 10, "asc")).toBeGreaterThan(0);
    expect(compareValues(null, 10, "desc")).toBeGreaterThan(0);
  });
});

describe("selection helpers", () => {
  it("computes allSelected, someSelected, and toggles cleanly", () => {
    const visible = [1, 2, 3];
    let sel = new Set<number>();

    expect(computeSelectionState(visible, sel)).toEqual({
      allSelected: false,
      someSelected: false,
      selectedVisibleCount: 0,
    });

    sel = toggleRowSelection(sel, 2);
    expect(computeSelectionState(visible, sel)).toEqual({
      allSelected: false,
      someSelected: true,
      selectedVisibleCount: 1,
    });

    sel = toggleAllVisibleSelection(sel, visible);
    expect(computeSelectionState(visible, sel)).toEqual({
      allSelected: true,
      someSelected: false,
      selectedVisibleCount: 3,
    });

    sel = toggleAllVisibleSelection(sel, visible);
    expect(sel.size).toBe(0);
  });
});

describe("buildCsv", () => {
  it("escapes quotes, commas, and newlines properly", () => {
    const csv = buildCsv(["Company", "Error"], [['Acme, Inc.', 'Said "403"\nBlocked']]);
    expect(csv).toBe('Company,Error\r\n"Acme, Inc.","Said ""403""\nBlocked"');
  });
});

describe("getPaginationItems", () => {
  it("returns all pages when totalPages <= 7 and compact ellipsis ranges for large totals", () => {
    expect(getPaginationItems(0, 5)).toEqual([0, 1, 2, 3, 4]);
    expect(getPaginationItems(0, 198)).toEqual([0, 1, 2, 3, "ellipsis", 197]);
    expect(getPaginationItems(3, 198)).toEqual([0, "ellipsis", 2, 3, 4, "ellipsis", 197]);
    expect(getPaginationItems(196, 198)).toEqual([0, "ellipsis", 194, 195, 196, 197]);
  });
});
