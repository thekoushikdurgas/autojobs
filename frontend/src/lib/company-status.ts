import type { Company } from "@/lib/types";

/**
 * Live Errors metric — matches monitoring `failing_sources`:
 * enabled company with an enabled source that has last_error or consecutive_failures > 0.
 * Paused sticky last_error rows must NOT inflate the Errors chip.
 */
export function companyHasLiveError(company: Company): boolean {
  if (!company.is_enabled) return false;
  return company.sources.some(
    (s) =>
      s.is_enabled &&
      (Boolean(s.last_error) || (s.consecutive_failures ?? 0) > 0)
  );
}
