import { describe, expect, it } from "vitest";
import { formatIST, scoreTier } from "./format";

describe("scoreTier", () => {
  it("classifies excellent, good, low, and unscored values", () => {
    expect(scoreTier(85.2).label).toContain("Excellent");
    expect(scoreTier(65.0).label).toContain("Good");
    expect(scoreTier(52.4).label).toContain("Low");
    expect(scoreTier(null).label).toBe("Unscored");
  });
});

describe("formatIST", () => {
  it("returns placeholder for missing or invalid dates", () => {
    expect(formatIST(null)).toBe("—");
    expect(formatIST("not-a-date")).toBe("—");
  });

  it("formats valid ISO UTC timestamp", () => {
    const out = formatIST("2026-11-27T08:30:00Z");
    expect(out).not.toBe("—");
    expect(out).toContain("2026");
  });
});
