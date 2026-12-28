# Regression Test Report — AutoJobs (Phase G)

**Date:** 2026-12-27  
**Executor:** Agent 18 + QA Lead (`verifier-2`)

## 1. Backend Regression Suite (`pytest`)

- **Command:** `backend\.venv\Scripts\python.exe -m pytest -v` (run in `backend/`)
- **Environment:** Python `3.13.14`, pytest `9.2.0`, `anyio-4.16.0`, `asyncio-1.5.0`, `cov-7.1.0`, `respx-0.23.1`
- **Result:** **211 passed, 0 failed, 0 skipped**
- **Duration:** `637.32s` (`0:10:37`)
- **Exit Code:** `0`

### Scope Verified
All 211 tests in `backend/tests/` passed, covering:
- ATS adapters & error/normalization/timeout fixes (`test_adapter_error_fixes.py`, `test_adapter_normalization_fixes.py`, `test_adapters_and_api.py`, `test_ats_adapter_fixes.py`, `test_adaptive_backoff.py`)
- API endpoints & monitoring (`test_api_fixes.py`, `test_forge_api.py`, `test_worker_heartbeat.py`)
- Scraping, career discovery & job lifecycle (`test_scraping_discovery_and_lifecycle.py`, `test_hardening.py`)
- Unified matching/scoring pipeline & ResumeForge (`test_unified_pipeline.py`, `test_pipeline_forge_fixes.py`, `test_pipeline_matching_fixes.py`)
- Outreach, bounce/DNC, follow-ups, contacts & intelligence (`test_bounce_dnc_fixes.py`, `test_campaign_replies.py`, `test_contacts_and_intelligence.py`, `test_followups_pagination.py`, `test_pipeline_outreach_fixes.py`, `test_policy_and_delivery.py`, `test_referral_followup_and_replies.py`, `test_ai_ark_service.py`, `test_revauto_service.py`)
- Telegram audit/commands & worker/mail fixes (`test_telegram_audit_and_commands.py`, `test_worker_and_mail_fixes.py`)

## 2. Backend ASGI API Smoke Suite

- **Result:** **20 passed, 0 failed** in `12.56s` against isolated in-memory SQLite.
- See [API_TEST_REPORT.md](file:///e:/durgas/durgas_ai/Autojobs/API_TEST_REPORT.md) for full endpoint matrix.

## 3. Frontend Regression & Verification

- **TypeScript (`npx.cmd tsc --noEmit` in `frontend/`):** **PASSED** (exit code `0`, 0 errors)
- **Unit & Integration (`.\node_modules\.bin\vitest.cmd run --pool=vmThreads --testTimeout=15000` in `frontend/`):** **PASSED** — **8 test files passed, 49 tests passed, 0 failed** (`118.44s`)
  - `src/lib/api.test.ts` (2 tests)
  - `src/lib/format.test.ts` (3 tests)
  - `src/lib/company-status.test.ts` (5 tests)
  - `src/components/ui/overlays.test.tsx` (7 tests)
  - `src/lib/table.test.ts` (5 tests)
  - `src/app/__tests__/pages.test.tsx` (10 tests)
  - `src/components/forge/GitHistoryDrawer.test.tsx` (1 test)
  - `src/app/__tests__/outreach.test.tsx` (16 tests)
- **Production Build (`npx.cmd next build`) / Playwright E2E:** `next build` did not complete within 3m+ and was cancelled; Playwright E2E on port 3200 was not run.
