# Failed companies report

_Exported on 12/3/2026 at 06:21:28 GMT+5:30 from Cursor (3.32.10)_

---

**User**

check the online db and tell me why 439 companies are failed why can you check once properly and give me full report

---

**Cursor**

I'll inspect how company failures are tracked in the app and query the online DB for the 439 failed companies.

Neon needs auth first — I'll connect that and dig into how company failure status is modeled in the backend.

Neon is connected. Next I’ll locate the Autojobs project and pull failure breakdowns from the live DB.

Ask mode is blocking the Neon MCP write path, so I’ll query via read-only SQL if a DB connection is available, and fall back to any existing failure reports in the repo.

Production DB is on EC2, not Neon. Checking the live API/dashboard next for the failing-company counts.

API is healthy. I'll open the live dashboard and pull the current failed-company breakdown.

I can’t complete a live failure report from **Ask mode**.

### What’s blocking it

- Production API is up: `https://api.184-196-137-240.sslip.io/api/v1/health` → `{"status":"ok"}`
- Company/monitoring data needs auth (`/api/v1/monitoring/overview` returns **401**)
- Ask mode blocks Neon SQL, shell/`psql`, and browser login — so I can’t query `company_sources` or open the dashboard with a session

### How “439 failed” is counted

On `/companies`, a company is an **Error** if any source has `last_error` set **or** `consecutive_failures > 0` (not only paused). That’s why the Errors chip can stay high even when many sources are still “Active.”

### What I need from you

Switch to **Agent mode** and ask again (e.g. “audit why 439 companies failed”). I’ll then:

1. Query live Postgres on EC2 for exact counts  
2. Break down by `source_type`, HTTP/error class, enabled vs paused  
3. List top error messages + sample companies  
4. Give root-cause buckets and fix priority  

Without Agent mode I can only confirm the API is healthy and how the Errors counter is defined — not why those 439 rows failed.

---

**User**

read this images and audit why 439 companies failed

---

**Cursor**

I'll audit the 439 Errors from your screenshot against the live DB and break down the failure causes.

Local Docker is down, so I'll pull the failure audit from the live EC2 API.

The live data splits cleanly: 417 paused sticky errors vs 22 still-active failures. Digging into both buckets next.

## Verdict

**439 is mostly historical sticky errors, not 439 currently broken scrapes.**

Live prod totals match your screenshot: **Active 606 / Paused 417 / Errors 439 / All 1023**.

| Bucket | Count | Meaning |
| --- | ---: | --- |
| Errors tab total | **439** | Any company with `last_error` or `consecutive_failures > 0` |
| Already paused (sticky) | **417** | Auto-paused; error text still stored → still counted as Errors |
| Still Active & failing now | **22** | Real ongoing scrape failures (matches `failing_sources`) |

Your screenshot shows Active rows first (Errors sorts enabled companies to the top). That’s why you mostly see `generic_html` + **HTTP 429** / timeouts — those are the 22 live ones, not the full 439.

---

## What the 439 actually are

### 1) Adapter

- **generic_html: 437**
- **workday: 2** (paused hard failures)

Almost everything is scraping corporate `/careers` marketing pages, not ATS APIs.

### 2) Error classes (all 439)

| Cause | Count | Share |
| --- | ---: | ---: |
| Connect / DNS / SSL failures | **156** | 36% |
| HTTP 403 Forbidden (WAF/bot block) | **131** | 30% |
| HTTP 404 Not Found (dead URL) | **109** | 25% |
| HTTP 429 rate limit | **13** | 3% |
| Timeouts | **13** | 3% |
| Other (5xx, disconnect, 401/406/422, etc.) | **17** | 4% |

**402 / 439 never had a successful scrape** (`last_success = -`).

### 3) Paused sticky errors (417)

Already disabled by auto-pause, but still inflate Errors:

| Paused reason | Count |
| --- | ---: |
| 403 Forbidden | 131 |
| 404 Not Found | 109 |
| SSL/TLS broken | 50 |
| Timeout | 48 |
| Other connect fail | 34 |
| DNS dead (`Errno -5` / no hostname) | 32 |
| Other | 13 |

Examples: `aschulman.com`, `aglresources.com`, `aksteel.com` → dead/acquired domains; many `/careers` paths 403/404.

### 4) Still Active failures (22) — matches your screenshot

| Company | Error |
| --- | --- |
| Ametek, Asbury, Broadridge, Constellation Brands, Cracker Barrel, IHS, Intuit, Iron Mountain, Live Nation, Northern Trust, Prudential, Towers Watson, Yahoo | **HTTP 429** |
| Farmers, MetLife, PNC, Stanley Black & Decker, Tenet | **Timeouts** |
| Cameron International | **ReadError** |
| Flowers Foods | **Server disconnected** |
| Graybar | **HTTP 525** |
| U.S. Steel | **HTTP 503** |

9 of these 22 have never succeeded.

---

## Root causes

1. **Errors counter is sticky**  
   Pausing does not clear `last_error` / `consecutive_failures`, so Errors stays ~439 even when only 22 are live.

2. **Wrong source type for Fortune-style catalogs**  
   `generic_html` on `https://company.com/careers` hits marketing sites / WAFs, not Greenhouse/Lever/Workday job APIs.

3. **Dead catalog URLs**  
   Large chunk are renamed/acquired companies with broken DNS, SSL, or 404 careers pages.

4. **Bot / rate-limit pressure on remaining actives**  
   The visible Active failures are mostly **429** and intermittent network drops — sites throttling repeated polls.

5. **Monitoring overview is honest; Companies Errors is not**  
   Overview `failing_sources = 22` = currently failing enabled sources. Companies **Errors = 439** includes paused history.

---

## Fix priority

1. **UI/metric:** Errors = enabled + currently failing only; or clear `last_error` when pausing / add “Paused with error” vs “Live error”.
2. **Remediate 22 actives:** back off on 429, map Intuit/etc. to real ATS URLs where possible.
3. **Clean 417 paused:** delete/disable defunct domains; remigrate recoverable ones to Workday/Greenhouse/Lever.
4. **Stop mass-polling generic `/careers`** that never succeeded (393 paused never-succeeded).

I can next implement sticky-error clearing + remediating the 22 active 429/timeout sources if you want.

---

**User**

audit  Identify all errors and warnings, then resolve them one by one by calling the api and run new or old test cases for this.  Learn, understand, and analyze deeply, breaking tasks into smaller steps

---

**Cursor**

I'll map every error/warning class to concrete fix steps, API calls, and existing tests — Ask mode means I can only plan and guide, not execute the fixes.

I'm in **Ask mode**, so I can't call the prod API, edit code, or run tests from here. Below is the full resolve-one-by-one playbook from the live audit. Switch to **Agent mode** if you want me to execute it.

---

## What “439 Errors” really is

| Layer | Count | Status |
| --- | ---: | --- |
| UI Errors chip | **439** | `last_error` OR `consecutive_failures > 0` (includes paused) |
| Already paused sticky | **417** | Not polling; error text left behind |
| Live Active failures | **22** | Real work left |
| Monitoring `failing_sources` | **22** | Correct operational metric |

So resolve in two tracks: **(A) 22 live failures** and **(B) 417 sticky / dead sources**, then **(C) metric/UI so this doesn’t look broken again**.

---

## Deep breakdown → resolve order

### Track A — Live Active (22) — do first

| Step | Error class | Count | Examples | Resolve action | Verify |
| --- | --- | ---: | --- | --- | --- |
| A1 | HTTP 429 | 13 | Ametek, Intuit, Yahoo, Iron Mountain… | Back off + `POST /api/v1/companies/{id}/check-now` after cooldown; if never-succeeded, pause or remap ATS | Re-fetch company; `last_error` null or paused |
| A2 | Timeouts | 5 | Farmers, MetLife, PNC, Stanley, Tenet | Raise timeout only if ATS; else pause unverified generic | check-now + runs history |
| A3 | Read/disconnect | 2 | Cameron, Flowers | Retry once; if repeats, pause | check-now |
| A4 | HTTP 525 / 503 | 2 | Graybar, U.S. Steel | Transient: retry; hard origin SSL → pause | check-now |

**API sequence per company (prod):**

1. `POST /api/v1/auth/login`
2. `GET /api/v1/companies/{id}` — note `source_type`, `last_error`, `consecutive_failures`
3. `POST /api/v1/companies/{id}/check-now` — enqueue scrape
4. Wait ~30–90s → `GET /api/v1/companies/{id}/runs` + company again
5. If still 429 after 2 tries → `PATCH /api/v1/companies/{id}` `{ "is_enabled": false }` (or fix URL to real ATS)

**Never-succeeded actives (9):** Ametek, Asbury, Constellation Brands, Cracker Barrel, Iron Mountain, Live Nation, Northern Trust, Towers Watson, Yahoo — highest chance they never work as `generic_html`; prefer pause or ATS remap, don’t keep hammering.

---

### Track B — Paused sticky (417) — batch by cause

| Step | Cause | Count | Resolve |
| --- | --- | ---: | --- |
| B1 | HTTP 404 | 109 | Dead careers URL → delete or keep paused; clear sticky error only if you change Errors metric |
| B2 | HTTP 403 | 131 | WAF on `/careers` → probe ATS (`greenhouse`/`lever`/`workday`) or leave paused |
| B3 | DNS / SSL / connect | ~116 | Defunct/acquired domains → disable/delete via remediate |
| B4 | Timeout (paused) | 48 | Leave paused unless curated ATS migration exists |
| B5 | Workday hard (2) | 2 | Fix tenant/site slug or keep paused |

**Existing CLI (best for B, not HTTP API):**

```bash
# dry-run first
python -m app.cli remediate-sources --dry-run --probe-ats

# apply curated migrations + ATS probe + auto-pause leftovers
python -m app.cli remediate-sources --probe-ats

# optional: hard-delete known defunct domains
python -m app.cli remediate-sources --probe-ats --delete-defunct
```

`remediate_failing_sources` already: curated migrations → ATS probe upgrades → defunct handling → `auto_pause_failing_companies`, and **clears `last_error` / `consecutive_failures` only on successful migrate/upgrade**.

---

### Track C — Product bugs that inflate “439”

| Issue | Where | Fix |
| --- | --- | --- |
| Errors includes paused sticky rows | `frontend/.../companies/page.tsx` `hasError` | Count only enabled sources with error, **or** clear error fields when pausing |
| Auto-pause leaves `last_error` set | `maintenance_service.auto_pause_failing_companies` | On pause: keep last_error for audit **or** split UI into “Live errors” vs “Paused with history” |
| Overview vs Companies mismatch | `monitoring.py` vs companies page | Align Errors chip with `failing_sources` definition |

---

## Tests to run (existing + gaps)

### Run existing (after each track)

```bash
cd backend
pytest tests/test_hardening.py -q
pytest tests/test_adaptive_backoff.py -q
pytest tests/test_adapters_and_api.py -q
# focused:
pytest tests/test_hardening.py::test_auto_pause_hard_and_transient_errors -q
pytest tests/test_hardening.py::test_hard_source_error_covers_406_redirects_and_cloudflare_52x -q
pytest tests/test_hardening.py::test_remediate_failing_sources_dry_run_and_apply -q
pytest tests/test_adaptive_backoff.py::test_unverified_generic_html_timeouts_auto_pause_immediately -q
```

### New tests worth adding (not present yet)

1. **Errors metric:** company with `is_enabled=false` + `last_error` set does **not** count as live failing (API/overview or frontend helper).
2. **Sticky clear on pause:** auto-pause either clears counters or exposes `paused_with_error` separately.
3. **429 never-succeeded generic_html:** after ≥3 failures → auto-pause (`unverified_generic_html_waf_429`) — assert against Ametek-like fixture.
4. **check-now API:** enqueue returns `queued_source_ids`; mocked adapter success clears `last_error`.
5. **Remediate idempotency:** second `remediate_failing_sources` doesn’t re-count already-fixed rows.

---

## Recommended execution plan (small steps)

1. **Baseline** — login → `GET /monitoring/overview` + `GET /companies` → confirm Errors 439 / failing_sources 22  
2. **A1 only** — pick 3× 429 (e.g. Intuit, Broadridge, Yahoo) → check-now → record outcome  
3. **A2–A4** — remaining 9 actives same way  
4. **Pause hopeless never-succeeded actives** still on 429  
5. **Run hardening + adaptive backoff tests**  
6. **B dry-run** `remediate-sources --dry-run --probe-ats` → review counts  
7. **B apply** without `--delete-defunct` first  
8. **Re-baseline** overview + companies Errors  
9. **C code fix** for sticky Errors (needs Agent mode)  
10. **Add new metric/pause tests** → full `pytest` gate  

---

## Warnings (not hard errors, but important)

- Polling 600+ `generic_html` careers pages from one EC2 IP **causes** the 429s.  
- Prod `SCRAPER_USER_AGENT` is bot-like in `.env`, but `http_client` already falls back to Chrome UA if UA contains `autojobsbot` — OK, still not enough vs WAF.  
- `check-now` needs Celery worker alive (overview showed workers OK earlier).  
- Don’t mass-re-enable the 417 paused without ATS remap — you’ll recreate 439.

---

**Next:** switch to **Agent mode** and say “execute Track A then B” — I’ll call the API company-by-company, run the pytest suites above, and only then touch sticky-error / remediations.

---

## Follow-up (executed 2026-12-03) — Tracks A/B/C

### Before → After

| Metric | Before | After |
| --- | ---: | ---: |
| Sticky Errors (old UI metric) | 439 | 417 |
| Live Errors (new UI metric / `failing_sources`) | 22 | **8** |
| Active companies | 606 | 612 |

### Actions taken

- **Track A:** check-now on 24 live failures; recovered Cameron + Graybar; paused 9 never-succeeded 429s.
- **Track B:** `remediate-sources --probe-ats` on EC2 → curated 3, probed ATS upgrades 15, defunct disabled 15 (no delete).
- **Track C:** `companyHasLiveError` — Errors chip counts only enabled company + enabled source failures ([frontend/src/lib/company-status.ts](../frontend/src/lib/company-status.ts)).
- **Tests:** hardening + adaptive backoff 18 passed; frontend company-status 5 passed; added 429 WAF pause, remediate idempotency, check-now enqueue tests.
- Restarted `autojobs_worker` on EC2; monitor heartbeat remains alive.

### Remaining live failures (8)

Broadridge, Farmers, Flowers Foods, General Motors (workday 429 after remap), IHS, PNC, Prudential, Stanley Black & Decker — prior success + transient 429/timeout; left enabled for adaptive backoff.

### Deploy note

Frontend Errors-chip fix ships with Amplify on next push to `main`. Until then, API `failing_sources` is the truthful live count.
