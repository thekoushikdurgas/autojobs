# API Test Report — AutoJobs Backend (Phase G)

**Date:** 2026-12-27  
**Environment:** Isolated FastAPI ASGI (`httpx.AsyncClient` + `ASGITransport`) against in-memory SQLite (`sqlite+aiosqlite:///:memory:`), `APP_ENV=test`, production DB untouched.  
**Executor:** Agent 18 + QA Lead (`verifier-2`)  
**Total:** 20 / 20 passed (0 failed) in `12.56s`

## Smoke Test Matrix

| # | Endpoint | Method | Expected | Actual | Result | Notes |
|---|----------|--------|----------|--------|--------|-------|
| 1 | `/api/v1/health` | `GET` | `200` | `200` | PASS | Health check |
| 2 | `/api/v1/auth/register` | `POST` | `201` | `201` | PASS | Registered `smokeuser` |
| 3 | `/api/v1/auth/login` | `POST` | `200` | `200` | PASS | Logged in as `smokeuser` |
| 4 | `/api/v1/auth/login` | `POST` | `200` | `200` | PASS | Logged in as `admin` for admin-gated routes |
| 5 | `/api/v1/companies` | `POST` | `201` | `201` | PASS | Created `SmokeTest Corp` |
| 6 | `/api/v1/companies` | `GET` | `200` | `200` | PASS | Listed companies |
| 7 | `/api/v1/companies/{id}` | `PATCH` | `200` | `200` | PASS | Updated company notes |
| 8 | `/api/v1/companies/{id}/sources` | `POST` | `201` | `201` | PASS | Added Greenhouse source |
| 9 | `/api/v1/companies/{id}/sources/{source_id}` | `PATCH` | `200` | `200` | PASS | Disabled source |
| 10 | `/api/v1/companies/{id}/sources/{source_id}` | `DELETE` | `204` | `204` | PASS | Deleted source |
| 11 | `/api/v1/companies/{id}/discover-sources?auto_add=true` | `POST` | `200` | `200` | PASS | `discover_career_sources` stubbed to avoid external HTTP |
| 12 | `/api/v1/companies/{id}/check-now` | `POST` | `200` | `200` | PASS | Celery dispatch lock & `.delay()` stubbed |
| 13 | `/api/v1/resume` | `POST` | `201` | `201` | PASS | Created structured resume version (`trigger_rescore_and_invalidate_cache` stubbed) |
| 14 | `/api/v1/resume/upload` | `POST` | `201` | `201` | PASS | Uploaded `.txt` resume |
| 15 | `/api/v1/resume/{id}/activate` | `POST` | `200` | `200` | PASS | Activated created resume version |
| 16 | `/api/v1/resume/rescore` | `POST` | `200` | `200` | PASS | Triggered rescore |
| 17 | `/api/v1/jobs` | `GET` | `200` | `200` | PASS | Listed jobs (with seeded `JobPosting`) |
| 18 | `/api/v1/jobs/company-quality-metrics` | `GET` | `200` | `200` | PASS | Per-company quality metrics |
| 19 | `/api/v1/jobs/bulk-rescore` | `POST` | `200` | `200` | PASS | Bulk-rescored seeded job |
| 20 | `/api/v1/monitoring/overview` | `GET` | `200` | `200` | PASS | System overview metrics |
