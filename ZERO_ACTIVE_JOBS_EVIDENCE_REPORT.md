# Zero Active Jobs Evidence Report — AutoJobs

**Audit Baseline Source:** `backend\data\backups\20261219_223425\autojobs_backup.sqlite` (live EC2 PostgreSQL unreachable/firewalled from host)  
**Reconciliation:** `SELECT COUNT(*) FROM companies` = **1228** = **578** already active + **650** zero-active (**650 / 650** reconciled, `reconciled=True`)  
**Zero-Active Breakdown:** `649` companies with `0` total jobs + `1` company with `>0` closed jobs and `0` open jobs.

## 1. Evidence-Backed Classification (650 / 650 Companies)

No failed, WAF-blocked, or retention-filtered scrape is classified as genuine zero vacancies (`genuine_zero_vacancies_count = 0`).

| Classification | Count | Category |
| --- | ---: | --- |
| `broken_or_unreachable_domain` | 415 | Broken / Unreachable |
| `external_blocker_waf_or_rate_limit` | 69 | External Blocker |
| `recoverable_http_200_unmatched_dom` | 46 | Recoverable |
| `recoverable_alternate_career_url_200` | 42 | Recoverable |
| `recoverable_discovered_unsupported_ats` | 38 | Recoverable |
| `recoverable_discovered_supported_ats` | 24 | Recoverable |
| `recoverable_ats_has_jobs` | 14 | Recoverable |
| `recoverable_spa_shell_needs_playwright_or_ats` | 2 | Recoverable |

## 2. Controlled Rescraping Before/After Summary (`48` Tested Companies)

- **Tested on isolated local copy (`.tmp/local_audit_work.sqlite` via `127.0.0.1:8011`):** `48` companies
- **Recovered Companies:** **7**
- **Open Jobs Before -> After:** `0` -> **`154`** (`+154`)
- **Total Jobs Before -> After:** `1` -> **`155`** (`+154`)

### Recovered Companies Detail

| ID | Company | Classification | Source Type | Source URL | Open Before -> After | Total Before -> After |
| ---: | --- | --- | --- | --- | ---: | ---: |
| 128 | Massachusetts Mutual Life Insurance | `recoverable_alternate_career_url_200` | `generic_html` | https://careers.massmutual.com | 0 -> **14** | 0 -> **14** |
| 149 | Occidental Petroleum | `recoverable_discovered_supported_ats` | `workday` | https://oxy.wd5.myworkdayjobs.com/Corporate | 0 -> **20** | 0 -> **20** |
| 203 | Altria Group | `recoverable_alternate_career_url_200` | `generic_html` | https://careers.altria.com | 0 -> **11** | 0 -> **11** |
| 504 | Kelly Services | `recoverable_discovered_supported_ats` | `workday` | https://kellyservices.wd503.myworkdayjobs.com/corporatecareers-kellyservices-com | 0 -> **40** | 0 -> **40** |
| 560 | Constellation Brands | `recoverable_discovered_supported_ats` | `workday` | https://cbrands.wd5.myworkdayjobs.com/CBI_External_Careers | 0 -> **20** | 0 -> **20** |
| 644 | Patterson | `recoverable_discovered_supported_ats` | `workday` | https://pattersoncompanies.wd501.myworkdayjobs.com/PDCO | 0 -> **11** | 0 -> **11** |
| 1007 | Primoris Services | `recoverable_discovered_supported_ats` | `workday` | https://prim.wd108.myworkdayjobs.com/Primoris/ | 0 -> **38** | 0 -> **38** |

## 3. Resolution Status Across All 650 Companies

| Resolution Status | Count |
| --- | ---: |
| `recoverable_pending_or_rate_limited` | 145 |
| `broken_or_unreachable` | 415 |
| `external_blocker` | 69 |
| `retention_filtered_or_stale_ats_jobs` | 14 |
| `recovered_open_jobs` | 7 |

## 4. Resolved Issues & Remaining Blockers / Errors

### Resolved in Code (`#53`, `#64`, verified `#65`)
- **Workday deep-link normalization & HTML entity cleanup** (`backend/app/services/discovery_service.py`, `backend/app/adapters/workday.py`): strips `/job/.../apply` suffixes to board roots and unescapes HTML entities in extracted ATS URLs.
- **`POST /api/v1/companies/{id}/check-now` 500 on offline Celery/Redis** (`backend/app/api/companies.py`): now catches broker `OperationalError`, releases dispatch lock, and returns `200 OK` with `broker_unavailable: True` (verified in `#65` after initial `500` in `.tmp/rescrape_before_after.json`).
- **Eightfold request headers** (`backend/app/adapters/eightfold.py`): added `Origin`, `Referer`, and `X-Requested-With` headers.

### Remaining Blockers & Errors
- **External WAF / 403 / 429 Blockers (`69` companies + Eightfold `#461 NetApp`, `#558 Activision Blizzard`):** External WAF/session gates return HTTP 403/429 (not bypassed).
- **30-Day `retention_cutoff` (`14` `recoverable_ats_has_jobs` companies):** SmartRecruiters/Ashby APIs returned live postings (e.g., Office Depot `87`, Parker-Hannifin `13`, CBS `1`), but `ingest_discovered_jobs` intentionally skips postings with `source_published_at < now - 30 days`.
- **Workday 429s under burst testing:** Concurrent 48-company script bypassed `scheduler_tasks.py` `MAX_WORKDAY_DISPATCH_PER_TICK=3` stagger.
- **Unsupported ATS platforms (`38`+ companies):** `phenom`, `successfactors`, `ukg`, `avature`, `icims`, `oraclecloud`, `dayforce`, `taleo`.
- **Broken/Unreachable domains (`415` companies):** 404/DNS/connect timeout/TLS failures across probed URLs.

Full machine-readable per-company evidence is in [zero_active_jobs_evidence.json](file:///e:/durgas/durgas_ai/Autojobs/zero_active_jobs_evidence.json) and [zero_active_jobs_evidence.csv](file:///e:/durgas/durgas_ai/Autojobs/zero_active_jobs_evidence.csv).
