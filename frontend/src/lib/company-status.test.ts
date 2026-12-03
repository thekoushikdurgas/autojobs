import { describe, expect, it } from "vitest";
import { companyHasLiveError } from "@/lib/company-status";
import type { Company, CompanySource } from "@/lib/types";

function src(partial: Partial<CompanySource>): CompanySource {
  return {
    id: 1,
    company_id: 1,
    source_type: "generic_html",
    source_url: "https://example.com/careers",
    config_json: {},
    is_enabled: true,
    last_attempt_at: null,
    last_success_at: null,
    last_error: null,
    consecutive_failures: 0,
    last_raw_html_hash: null,
    last_listing_hash: null,
    ...partial,
  };
}

function company(partial: Partial<Company> & { sources: CompanySource[] }): Company {
  return {
    id: 1,
    name: "Example",
    slug: "example",
    careers_url: "https://example.com/careers",
    is_enabled: true,
    notes: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...partial,
  };
}

describe("companyHasLiveError", () => {
  it("counts enabled company with enabled source last_error", () => {
    const c = company({
      is_enabled: true,
      sources: [src({ is_enabled: true, last_error: "TransientHTTPError: HTTP 429" })],
    });
    expect(companyHasLiveError(c)).toBe(true);
  });

  it("counts enabled company with consecutive_failures > 0", () => {
    const c = company({
      is_enabled: true,
      sources: [src({ is_enabled: true, consecutive_failures: 2 })],
    });
    expect(companyHasLiveError(c)).toBe(true);
  });

  it("does not count paused company with sticky last_error", () => {
    const c = company({
      is_enabled: false,
      sources: [
        src({
          is_enabled: false,
          last_error: "HTTPStatusError: Client error '403 Forbidden'",
          consecutive_failures: 1,
        }),
      ],
    });
    expect(companyHasLiveError(c)).toBe(false);
  });

  it("does not count enabled company whose only failing source is disabled", () => {
    const c = company({
      is_enabled: true,
      sources: [
        src({
          is_enabled: false,
          last_error: "ConnectError: All connection attempts failed",
          consecutive_failures: 3,
        }),
      ],
    });
    expect(companyHasLiveError(c)).toBe(false);
  });

  it("returns false when healthy", () => {
    const c = company({
      is_enabled: true,
      sources: [src({ last_error: null, consecutive_failures: 0 })],
    });
    expect(companyHasLiveError(c)).toBe(false);
  });
});
