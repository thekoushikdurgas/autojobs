# AutoJobs System Architecture & DevOps Audit

**Auditor:** Agent 01 (`arch-auditor`)  
**Workspace:** `e:\durgas\durgas_ai\Autojobs`  
**Phase:** A (Read-Only Audit)

---

## 1. Repository Structure

| Path | Purpose |
| --- | --- |
| `backend/` | Python 3.11+ FastAPI REST API (`/api/v1/*`), SQLAlchemy 2.0 async models, Alembic migrations, Celery workers (`monitor`, `process`, `notify`, `forge`, `outreach`) + Beat scheduler, ResumeForge (`app/forge/`), Email (`app/mail/`), Outreach (`app/outreach/`). |
| `frontend/` | Next.js 15 App Router UI, TypeScript, Tailwind CSS, TanStack Table, Vitest unit tests, Playwright E2E (`frontend/e2e/app.spec.ts`). |
| `docker-compose.yml` | Local/single-host stack: `db` (Postgres 16), `redis` (Redis 7), `api` (:8000), `worker-monitor`, `worker-process`, `worker-forge`, `beat`, `frontend` (:3000), optional `nginx` (`profiles: ["proxy"]`). |
| `docker-compose.prod.yml` | Production Compose override. |
| `nginx/default.conf` | TLS reverse proxy routing `/api/` -> `api:8000` and `/` -> `frontend:3000`. |
| `start.bat` | 18-option Windows launcher (local CMD, Docker full/update/clean, hybrid DB+Redis, ResumeForge standalone). |
| `scripts/` | Operational scripts: `backup_db.sh`, `backup_mails.sh`, `ec2_bootstrap.sh`, `s3-lifecycle-30d.json`. |
| `docs/` | PRDs, design docs, and bundled legacy/subproject directories (`ResumeForge-main/`, `job_scraper/`, `scraper.server/`, `sync.server/`, `backend/`, `frontend/`, `data/`, `outreach-docs/`, `superpowers/`). |
| `graphify-out/` | Graphify AST/knowledge graph (`graph.json` — 4,452 nodes, `GRAPH_REPORT.md`, `graph.html`). |

---

## 2. Local Services & Environment Configuration

### Running Local Services
- **Docker Desktop:** Not running (`npipe:////./pipe/dockerDesktopLinuxEngine` unavailable).
- **PostgreSQL (5432), Redis (6379 / 16379), FastAPI/uvicorn (8000), Next.js (3000):** None currently listening locally.

### Environment & Connection Configuration
- **`backend/.env`**: Currently configured for **AWS EC2 Production** (`APP_ENV=production`):
  - **API Base URL:** `https://api.184-196-137-240.sslip.io` (`API_DOMAIN=api.184-196-137-240.sslip.io`)
  - **PostgreSQL:** `postgresql+asyncpg://...@184.196.137.240:5432/autojobs` (and `SYNC_DATABASE_URL` via `psycopg2`), `DB_POOL_SIZE=10`, `DB_MAX_OVERFLOW=10` (Celery uses `NullPool` in `backend/app/database.py`).
  - **Redis / Celery:** `redis://184.196.137.240:6379/0` (cache/locks), `/1` (broker), `/2` (result backend).
  - **CORS / Cookies:** `CORS_ORIGINS=https://main.d3fyp5tli5o3xv.amplifyapp.com`, `COOKIE_SECURE=true`.
  - **Integrations:** Telegram bot (`TELEGRAM_CHAT_ID=5603215765`), OpenSearch (`200.97.161.175:9200`), RevAuto, AI Ark.
- **`frontend/.env` & `frontend/.env.local`**: Both set `BACKEND_URL=https://api.184-196-137-240.sslip.io` (`http://localhost:8000` is commented out). `frontend/next.config.ts` rewrites `/api/:path*` -> `${BACKEND_URL}/api/:path*`.
- **Docker-vs-Host Rewrite Note:** `backend/app/config.py` (`Settings.model_post_init`) rewrites `@db:` -> `@localhost:` and `://redis:6379/` -> `://localhost:16379/` when running outside Docker, but does **not** rewrite explicit IP addresses (`184.196.137.240`). Running locally with the current `backend/.env` connects over WAN to the EC2 DB and Redis.

---

## 3. End-to-End System Architecture

```text
[Company Registration]
  POST /api/v1/companies | /import (companies.py -> company_service.py)
  -> Creates Company + 1x CompanySource; _infer_source_type() maps to ADAPTER_REGISTRY
         |
         v
[Career Discovery & Scheduling]
  Celery Beat (scheduler_tasks.py: dispatch_due_checks every 60s)
  -> Filters enabled CompanySource by adaptive backoff interval
  -> Caps Workday/NVIDIA at 3/tick, total at 40/tick; sets Redis lock autojobs:monitor:queued:<id>
  -> Enqueues monitor_company_source on `monitor` queue
         |
         v
[Job Scraping]
  monitor_tasks.py (_monitor_source_async)
  -> Phase 1: Open DB, create MonitoringRun(status="running"), close DB
  -> Phase 2: adapter.run(company_slug) with ADAPTER_FETCH_TIMEOUT_SECONDS=75 (no DB session held)
  -> Phase 3: Reopen DB, ingest jobs, update MonitoringRun & adaptive backoff
         |
         v
[Deduplication & Lifecycle]
  job_ingestion_service.py (ingest_discovered_jobs)
  -> Locks CompanySource (FOR UPDATE on Postgres)
  -> Deduplicates open jobs by (company_source_id, source_job_id) then (company_source_id, fingerprint)
  -> Tracks content_hash diffs -> JobSnapshot; increments missing_run_count -> closes after 3 misses
  -> Matches closed jobs for reposts -> creates JobEvent ("new", "update", "repost")
         |
         v
[Location Filter, Resume Parsing & Matching]
  process_tasks.py (process_job_event on `process` queue)
  -> evaluate_location() (location_filter_service.py) sets JobPosting.location_eligibility
  -> If "eligible", fans out across active ResumeProfile per user:
       - Resume source 1: resume_service.py (pdfplumber/docx + regex over 41 KNOWN_SKILLS)
       - Resume source 2: forge/profile_parser.py (LLM-assisted VerifiedCareerProfile -> sync)
       - matching_service.py (score_and_persist_job): deterministic weighted score
         (skills, responsibilities, experience, title, unpossessed_gaps) -> JobMatch
  -> Enqueues NotificationOutbox (Telegram) + optional auto-tailor (`forge` queue)
         |
         v
[API Routes & Frontend Display]
  FastAPI (main.py): /api/v1/{health,auth,companies,jobs,resume,monitoring,notifications,settings,forge,users,mail,outreach}
  -> http_response_cache_middleware (in-process TTL cache scoped by user_id)
  -> Next.js 15 App Router (frontend/src/app/*) via /api/:path* rewrite + client sessionStorage cache (api.ts)
```

---

## 4. Architectural Gaps, Dead/Duplicate Code & Security Findings

### Security, SSRF & Secrets
1. **Private Key & Production Credentials in Workspace:**
   - `autojobs-ec2-key.pem` is present in the repository root.
   - `backend/.env` points to production EC2 Postgres/Redis (`184.196.137.240`) with `autojobs_dev_pass` and live third-party API keys.
2. **Playwright SSRF Gap (`backend/app/adapters/playwright_adapter.py`):**
   - `PlaywrightHtmlAdapter.fetch_jobs()` validates `self.source_url` via `validate_public_url` before launching Chromium, but does **not** intercept `page.route(...)` for redirects or subresource requests inside the browser. A 302 redirect or embedded request could reach `169.254.169.254` (EC2 IMDS) or localhost/internal services.
3. **DNS Resolution & Rebinding in `url_safety.py`:**
   - `validate_public_url()` defaults to `resolve_dns=False` during company creation/import, and silently ignores `socket.gaierror` when `resolve_dns=True` (`_validate_redirect` in `http_client.py`). There is also a TOCTOU window between `_validate_redirect` DNS check and `httpx` socket connection.
4. **In-Process Auth & HTTP Cache (`backend/app/services/cache.py`, `main.py`):**
   - `api_cache` is process-local. If `api` is scaled to multiple uvicorn workers, cache invalidations (`POST`/`PATCH`/`DELETE`) will not propagate across workers, potentially serving stale `auth:user:{id}` (5 min TTL) or `companies:list` (5 min TTL).

### Architectural & Pipeline Gaps
5. **Single `CompanySource` Creation / No Multi-Career-Page Management API:**
   - `CompanySource` supports 1-to-many sources per `Company`, and `scheduler_tasks.py` / `monitor_tasks.py` operate per `CompanySource`. However, `create_company()` (`backend/app/services/company_service.py`) only creates a single source from `careers_url`, and `backend/app/api/companies.py` has no endpoints to add, edit, or delete individual `CompanySource` records for a company.
6. **Matching Engine is Deterministic Heuristic Only (`backend/app/services/matching_service.py`):**
   - Scoring relies on `skill_taxonomy.py` synonym matching and token overlap, truncating job descriptions at `MATCH_DESC_MAX_CHARS = 4000`. There is no semantic embedding or LLM scoring in `matching_service.py` (LLM calls live only in `backend/app/forge/`).
7. **Regex-Only Resume Upload Parsing (`backend/app/services/resume_service.py`):**
   - `POST /api/v1/resume/upload` uses `parse_resume_text()`, which only detects skills present in the 41-entry `KNOWN_SKILLS` list and simple verb-based bullet heuristics, whereas `backend/app/forge/profile_parser.py` has an LLM-assisted parser.

### Dead / Duplicate Code & Repo Bloat
8. **Bundled Subprojects in `docs/`:**
   - `docs/` contains full copies of `ResumeForge-main/`, `job_scraper/`, `scraper.server/`, `sync.server/`, `backend/`, and `frontend/`, duplicating code already integrated into `backend/app/forge/`, `backend/app/adapters/`, and `backend/app/mail/`.
9. **Scratch / Error Artifacts in Root:**
   - `error.txt`, `backend/error.txt`, `website_scrape_error.md`, `commands.txt`, `promsts.txt` are tracked/present in the workspace root.
