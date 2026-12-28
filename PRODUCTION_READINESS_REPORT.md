# AutoJobs Production Readiness Report

**Date:** 2026-12-28  
**Independent Verifier:** Agent 18 + QA Lead (`verifier-2`)  
**Overall Readiness Verdict:** **CONDITIONAL PASS (Codebase Ready; Production Deployment Pending Live EC2 DB Sync & Open Hardening Items)**

---

## 1. Acceptance Criteria Scorecard

| # | Acceptance Criterion | Status | Verified Evidence |
|---|---|---|---|
| 1 | **Backend Regression Suite (`pytest -v`)** | **PASS** | **228 passed, 0 failed, 0 skipped** in `254.14s` (`0:04:14`) after all `#109`–`#112` fixes (includes `test_security_fixes.py`, `test_career_discovery_workflow.py`, `test_matching_labelled_cases.py`) |
| 2 | **Frontend TypeScript (`tsc --noEmit`)** | **PASS** | Exit code `0` (`0` errors) after `#109` confidence UI fix |
| 3 | **Frontend Unit & Integration (`vitest`)** | **PASS** | **8 test files passed, 49 tests passed, 0 failed** in `21.94s` (`--pool=vmThreads`) |
| 4 | **Frontend Production Build (`next build`) & Playwright E2E** | **PARTIAL** | `next build` stalled >3m on Windows earlier and was cancelled; Playwright E2E on port `3200` was not executed |
| 5 | **E2E API Execution (`uvicorn` + isolated local DB)** | **PASS** | **15 / 15 passed** on `127.0.0.1:8011` (`health`, `auth/login`, `companies` CRUD + `DELETE`, `sources` + canonical `400` dup guard, `discover-sources`, `discover-batch`, `check-now` offline-broker `200`, `resume`, `rescore`, `bulk-rescore`, `company-quality-metrics`, `monitoring/overview`) |
| 6 | **Company & Career-Source Reconciliation** | **PASS** | `1,228` companies = `578` active + `650` zero-active (`649` 0-total + `1` closed-only); `1,227` `CompanySource` rows (`699` healthy, `446` disabled, `82` failing); `0` duplicate canonical URLs/names/slugs |
| 7 | **Zero-Active-Jobs Investigation & Controlled Rescraping** | **PASS** | **650 / 650** classified with evidence (`0` misclassified as zero vacancies): `7` recovered (`+154` open jobs: `0 -> 154`), `145` recoverable pending/rate-limited, `14` retention-filtered (`30d` cutoff), `69` external WAF/403/429 blockers, `415` broken/unreachable domains |
| 8 | **Active Jobs & Matching Coverage (`100%` Eligible)** | **PASS** | `12,650` open jobs (`1,037` location-eligible across `66` companies): User 1 (`ResumeProfile #5`) `95.08% -> 100.0%` (`1,037/1,037`, `0` missing); User 2 (`ResumeProfile #7`) `100.0%` (`1,037/1,037`, `0` missing) |
| 9 | **Matching Quality (`60+` Ratios & Anti-Inflation Guard)** | **PASS** | User 1 `60+`: `36.35% (377) -> 50.53% (524)`, avg `54.49 -> 59.79`, `<50%` companies `54 -> 46`; User 2 `60+`: `42.43% (440) -> 55.35% (574)`, avg `54.38 -> 60.08`, `<50%` companies `49 -> 42`. Labelled negatives (`test_matching_labelled_cases.py`) verified `< 60` |
| 10 | **Enhanced Career Discovery & Ownership Verification** | **PASS** | `36`-company live batch: `97` newly discovered verified sources, `102` rejected sources (unrelated job boards & mismatched/CDN ATS tenants), `18` redirects detected; `myworkdaysite.com`, short-token (`>= 2` chars), and batch starvation fixes verified |
| 11 | **Code Knowledge Graph (`graphify update .`)** | **PASS** | Rebuilt `4,813` nodes, `14,073` edges, `293` communities (`exit 0`) |
| 12 | **Live Production EC2 PostgreSQL Sync / Rescore** | **BLOCKED** | Live EC2 PostgreSQL (`184.196.137.240:5432`) is firewalled/unreachable from this workstation; all DB audits and reprocessing ran on the `20261219_223425` backup / `.tmp/local_audit_work.sqlite` |

---

## 2. Resolved Issues (Verified in Code & Tests)

- **Discover Sources `NaN%` UI Bug:** `types.ts` + `companies/[id]/page.tsx` updated for `string | number` confidence (`"high"` / `"medium"`).
- **Forge HTTP Client SSRF (`settings_store.py`, `llm_client.py`):** Non-Ollama `base_url` validated via `validate_public_url` with `follow_redirects=False`; verified by `test_security_fixes.py` (4/4).
- **Discovery & Deduplication Bugs:** Fixed `myworkdaysite.com` adapter inference, `PATCH` cross-company canonical URL dedup (`company_service.py`), `Company` row `FOR UPDATE` lock in `ingest_discovered_jobs`, `run_incremental_discovery_batch` SQL starvation, short-token (`>= 2` chars) ownership checks (`3m`, `hp`, `ge`), Workday `seen_paths` pagination reset, and `POST /check-now` offline-broker `500 -> 200` handling.
- **Matching Root Causes (No Score Inflation):** SQL RDBMS -> `sql` inference, title synonym normalization (`developer`/`sde`/`swe` -> `engineer`), and bogus scraped YoE clamping (`> 20` min / `> 25` max).

---

## 3. Remaining Open Risks & Follow-Up Items

1. **Live EC2 Deployment & Backfill (`BLOCKED` from host):** Deploy updated backend/frontend to EC2 and run `rescore` / `discover-batch` against live PostgreSQL once connected inside the VPC/SSH.
2. **Open Security Hardening (`SECURITY_AUDIT_REPORT.md` / `#104`):**
   - Remove/rotate repo-root `autojobs-ec2-key.pem` and live credentials in local `backend/.env`.
   - Restrict `X-Forwarded-For` trust in `backend/app/api/auth.py` to configured trusted proxies.
   - Replace `verify=False` TLS fallback in `backend/app/adapters/generic.py` with custom CA bundle and enforce `resolve_dns=True` fail-closed DNS checks in `url_safety.py`.
3. **Performance / Coverage Follow-Ups:**
   - N+1 `JobMatch` flush loop in `process_tasks.py` / `jobs.py`, and full-table `CompanySource.source_url` scan in `company_service.py`.
   - `38`+ companies on unsupported ATS platforms (`phenom`, `successfactors`, `ukg`, `avature`, `icims`, `oraclecloud`, `dayforce`, `taleo`) and `69` external WAF/403/429 blockers.
   - Complete `next build` + Playwright E2E on port `3200` in CI/Linux environment.
