# Autojobs project analysis
_Exported on 11/28/2026 at 03:04:32 GMT+5:30 from Cursor (3.32.10)_

---

**User**

now thick about my project autojobs project , so thick about you scrape jobs and also tailors resume 65% match jobs and create resume proeplry thick about , Learn, understand, and analyze deeply, breaking tasks into smaller steps

---

**Cursor**

I dug through your entire `Autojobs` backend, workers, adapters, ResumeForge pipeline, and Docker setup. Here is the deep analysis of how your project works today, where the real gaps/bugs are, and how to break making **"scrape jobs → match ≥ 65% → tailor & create resume properly"** into clean, small steps.

---

### 1. The Big Picture: What You Already Built vs. What’s Missing

You actually have **two strong subsystems** already built in this repo:
1. **24/7 Scraping, Matching & Alerts (`app/workers/` + `app/adapters/` + `app/services/`)**:
   - Celery Beat (`backend/app/workers/scheduler_tasks.py`) dispatches up to 40 due company sources per tick, prioritizing structured ATS adapters (`nvidia`, `google`, `workday`, `eightfold`, `greenhouse`, `lever`, `ashby`, `smartrecruiters`).
   - `backend/app/workers/monitor_tasks.py` scrapes and ingests jobs (`job_ingestion_service.py` handles deduplication, snapshots, closure confirmation, and repost detection).
   - `backend/app/workers/process_tasks.py` runs the hard location filter (`location_filter_service.py`), scores the job against your resume (`matching_service.py`), and enqueues a Telegram alert if `total_score >= 65.0`.
2. **ResumeForge (`backend/app/forge/`)**:
   - A 4-stage grounded tailoring pipeline (`backend/app/forge/pipeline.py`):
     1. **Stage 1**: JD analysis (`analyzer.py`) + baseline score
     2. **Stage 2**: Deterministic `MatchPlan` + qualitative SDE II evaluation (`evaluator.py`)
     3. **Stage 3**: Bounded 2-pass generation (`generator.py`) with strict provenance validation (`validator.py` — blocks invented numbers, title/company drift, passive→lead verb escalation, unverified skills, weak openers, and AI clichés)
     4. **Stage 4**: Final evaluation + deterministic LaTeX export (`latex.py`) in `review` (diff-highlighted) and `clean` (submission-ready) modes.

**The core architectural gap:** These two subsystems are **not connected automatically**. Right now:
- `process_tasks.py` stops after enqueueing a Telegram message.
- Tailoring only happens when you manually click **Tailor resume** on `/jobs/[id]` (`frontend/src/app/jobs/[id]/page.tsx`), which calls `POST /api/v1/forge/runs/start` and runs it inside the FastAPI process via `asyncio.create_task`.
- And **PDF compilation silently fails inside Docker** because no LaTeX compiler is installed in the container.

---

### 2. Deep Analysis of Each Stage (With Concrete Code Findings)

#### A. Job Scraping & Data Quality
- **493 failing sources** (documented in `website_scrape_error.md`): Most failures (`161` HTTP 403 WAF blocks, `105` 404s, `54` timeouts, `51` SSL errors, `43` DNS errors) come from `generic_html` scraping corporate `/careers` landing pages instead of real ATS APIs.
- **Why this matters for resume tailoring**: ResumeForge’s `analyze_jd` needs a **full, structured job description** (requirements, responsibilities, tech stack). If a scraper only extracts a title and a 1-line snippet, both the 65% score and the tailored resume will be low quality.

#### B. The 65% Match Engine (`backend/app/services/matching_service.py`)
- Score formula (lines `261–292`):
  \[
  \text{Score} = 0.35 \cdot \text{Skills} + 0.30 \cdot \text{Responsibilities} + 0.20 \cdot \text{Experience} + 0.15 \cdot \text{Title}
  \]
- **Three subtle issues right around the 65% threshold**:
  1. **Fallback scores inflate empty JDs**: If a job has no extracted skills, `_score_skills` returns `60.0` (line `133`); if description < 20 chars, `_score_responsibilities` returns `55.0` (line `172`). Combined with a matching title (`100`) and default experience (`80`), a **blank job description can score > 65%** and trigger a wasted tailoring run.
  2. **Hard blockers don’t block alerts/tailoring**: `mandatory_blockers` (e.g., missing `CUDA`/`Rust`/`C++` or a `>3.5 yr` experience gap) are recorded, but `is_eligible_for_alert` (line `342`) only checks `location_eligibility == "eligible" and total_score >= threshold`.
  3. **Two separate resume tables**: AutoJobs matching reads `ResumeProfile`, while ResumeForge reads `VerifiedCareerProfileModel`. They only stay in sync when you manually trigger `POST /api/v1/forge/profiles/{profile_id}/sync-to-autojobs` (`backend/app/api/forge.py:562`).

#### C. Auto-Tailoring Execution (`backend/app/api/forge.py` & `backend/app/workers/`)
- **Runs in-process in FastAPI (`api/forge.py:937`)**: `asyncio.create_task(_bg_worker())` with in-memory `_LIVE_PROGRESS` dies if the API container restarts, has no concurrency limit, and cannot be triggered cleanly by `worker-process`.
- **No Celery queue for Forge**: `backend/app/workers/celery_app.py` only has `("monitor", "process", "notify")` with `task_time_limit=180`. LLM tailoring (4 LLM calls across stages + PDF compile) needs its own `forge` queue with low concurrency (`1–2`), rate-limit handling, and idempotency so a job isn’t tailored twice.
- **No "active/default" `VerifiedCareerProfile`**: The worker needs to know which `VerifiedCareerProfileModel` to use automatically when a ≥ 65% job arrives.

#### D. Creating the Resume Properly (`backend/app/forge/latex.py` & `backend/Dockerfile`)
- **Critical Bug #1 — No LaTeX compiler in Docker**: `backend/Dockerfile` (lines `9–14`) only installs `build-essential`, `libpq-dev`, `curl`, and `git`. It does **not** install `tectonic` or `texlive`/`pdflatex`. So `detect_compiler()` (`latex.py:276`) always throws `NoLatexCompilerError`, and `pipeline.py:223` silently catches and ignores it — meaning **no PDFs are actually built in Docker**.
- **Critical Bug #2 — Volume not shared with workers**: In `docker-compose.yml`, `autojobs_forge_data:/srv/autojobs/data/forge` is mounted **only** on `api` (line `67`), not on `worker-process`. Once a Celery worker runs ResumeForge, the API won’t be able to serve the generated `.tex` / `.pdf` files unless both mount that volume.
- **Resume Quality Gap — No 1-page / layout check**: Your `validator.py` is already very strong on factual grounding and writing quality, and `classic-single-column.tex` is clean and ATS-friendly. What’s missing is a **post-compile page-count check** (e.g., using `pypdf`/`pdfinfo` to verify the clean PDF is 1 page and, if it overflows to 2 pages by a few lines, tightening bullet count/spacing or triggering a compact pass).

---

### 3. Actionable Breakdown: Smaller Steps to Build This Properly

Here is the cleanest order to tackle this so each step is small, testable, and builds on the previous one:

#### Step 1 — Fix PDF Creation & Shared Storage (Foundation)
1. Install **`tectonic`** (fast, lightweight, self-contained single binary) or `texlive-latex-base` + `texlive-latex-extra` in `backend/Dockerfile`.
2. Mount `autojobs_forge_data:/srv/autojobs/data/forge` on the Celery worker(s) in `docker-compose.yml` as well as `api`.
3. Stop silently swallowing PDF compile errors in `pipeline.py:223` — record `pdf_compiled: bool` and `compile_error` on `TailoringRunModel` so you can see immediately if a PDF failed to build.

#### Step 2 — Clean Up Scraping & Enforce Minimum JD Quality
1. Disable/prune dead `generic_html` sources and migrate high-value companies to structured ATS adapters (`workday`, `eightfold`, `greenhouse`, `lever`, `ashby`, `smartrecruiters`), following `website_scrape_error.md`.
2. Add a **minimum JD quality guard** before tailoring (e.g., `len(job.description or "") >= 150`) so sparse/broken scrapes never trigger false ≥ 65% scores or garbage tailored resumes.

#### Step 3 — Unify Profile & Harden the 65% Gate
1. Add an `is_default` / `is_active` flag to `VerifiedCareerProfileModel` and auto-sync it to `ResumeProfile` whenever it is saved/updated (so matcher and tailor always share one source of truth).
2. Fix the empty-JD fallback in `matching_service.py` (don’t award `60.0` / `55.0` when skills/description are missing) and add a setting for whether `mandatory_blockers` should skip auto-tailoring.
3. Expand `SKILL_SYNONYMS` (or derive aliases from your `VerifiedCareerProfile` skills) so your 65% score accurately reflects your real stack.

#### Step 4 — Build the Automated `≥ 65%` → ResumeForge Worker Bridge
1. Add a dedicated Celery queue `forge` (`backend/app/workers/forge_tasks.py`) with concurrency `1–2` and `task_time_limit=300`.
2. Add idempotency check: skip if a `TailoringRunModel` already exists for `(job_posting_id, profile_id)` in `running` or `completed` state.
3. Add safety controls in settings:
   - `auto_tailor_enabled: bool`
   - `auto_tailor_min_score: float = 65.0`
   - `auto_tailor_daily_limit: int` (protects LLM API spend if a scrape discovers 50 matching jobs at once)
   - Priority ordering: tailor `>= 80%` jobs before `65–79%` jobs.
4. Trigger `tailor_job_posting.delay(job.id)` from `process_tasks.py` right after `score_and_persist_job` when eligible.

#### Step 5 — Make the Generated Resume Submission-Ready
1. After `compile_to_pdf`, check the page count of `resume.clean.pdf`:
   - If `pages > 1` (for standard 1-page SDE resumes), either automatically trim the lowest-priority bullet per entry / tighten vertical spacing and re-compile, or flag `page_overflow` in the UI.
2. Add a deterministic **filename convention** for downloads/attachments, e.g. `FirstName_LastName_<Company>_<Role>.pdf`.
3. Keep Loop B clarification questions non-blocking for background auto-runs (save them on the run so you can optionally answer them later in `/tailor/runs/[id]` to enrich your master profile).

#### Step 6 — Close the Loop in Telegram & Dashboard
1. Update `notification_service.py` so that:
   - Either you get the instant Telegram alert when a ≥ 65% job is found, and a **follow-up Telegram message with the compiled `resume.clean.pdf` attached** via `sendDocument` (plus direct links to `/tailor/runs/<run_id>` and the job's Apply URL) once tailoring finishes.
2. On `/jobs` and `/jobs/[id]`, show a clear badge for tailoring status (`Auto-tailoring…`, `PDF Ready`, `Needs Review`) with a 1-click **Download Clean PDF** button.

---

> **Note:** I’m currently in **Ask mode**, so I can only analyze and plan without modifying files. If you want to start implementing these steps (for example, starting with **Step 1: PDF compilation + shared volume** or **Step 4: the ≥ 65% auto-tailor Celery bridge**), switch to **Agent mode** and let me know which step you want to tackle first!

---

**User**

/resume route page this old  so remove ot and now  tailor will be new resume  tailor/profiles , Learn, understand, and analyze deeply, breaking tasks into smaller steps

---

**Cursor**

I analyzed every reference to `/resume`, `ResumeProfile`, and `/tailor/profiles` across both `frontend/` and `backend/`. Making `/tailor/profiles` the single Resume page is very clean, **as long as we handle a few hidden dependencies between the old matcher and ResumeForge**.

---

### 1. Deep Analysis: What Depends on `/resume` Today?

#### Frontend references
- `frontend/src/app/resume/page.tsx` — The old Resume Profile page (calls `/api/v1/resume/versions`, `/api/v1/resume`, `/api/v1/resume/{id}/activate`, `/api/v1/resume/upload`, `/api/v1/resume/rescore`).
- `frontend/src/components/shell/AppShell.tsx:30` — Sidebar item `{ href: "/resume", label: "Resume Profile", icon: FileText }` in `NAV_ITEMS` (alongside `{ href: "/tailor/profiles", label: "Verified Profiles" }` in `FORGE_NAV_ITEMS` at line `39`).
- `frontend/src/app/settings/page.tsx:128` — Calls `POST /api/v1/resume/rescore` to re-score open jobs after changing weights/threshold.
- `frontend/src/lib/types.ts:117` — `ResumeProfile` TypeScript interface (only used by `resume/page.tsx`).

#### Backend dependencies (critical!)
- **Job matching still reads `ResumeProfile`**, not `VerifiedCareerProfileModel`:
  - `backend/app/workers/process_tasks.py:60` & `:97` call `get_active_resume(db)` (from `resume_service.py`).
- **Existing bridge endpoint** (`backend/app/api/forge.py:562–610`): `POST /api/v1/forge/profiles/{profile_id}/sync-to-autojobs` already converts a `VerifiedCareerProfile` into a new active `ResumeProfile` version.
- **Backend tests**: `backend/tests/test_hardening.py:266–285` tests `/api/v1/resume/*`. So keeping the backend `ResumeProfile` table & `/api/v1/resume/rescore` endpoint intact while making `/tailor/profiles` the **only UI** (and auto-syncing under the hood) avoids breaking scoring or existing tests.

---

### 2. Three Hidden Gaps to Fix Before Retiring `/resume`

If you only delete `frontend/src/app/resume/page.tsx` without upgrading `/tailor/profiles` and its sync bridge, you will lose matching accuracy:

1. **`years_of_experience` is guessed badly during sync (`backend/app/api/forge.py:600`)**:
   ```python
   years_of_experience=max(1.0, float(len(prof.work) * 1.5))
   ```
   If you have 1 job lasting 4 years, sync sets `1.5` years — which can fail the experience score (20% of the 65% match) and trigger false blockers.
   - **Fix**: Add `years_of_experience: float | None` (and/or compute it from `work[].start_date`–`end_date`) on `VerifiedCareerProfile` and let you edit it directly on `/tailor/profiles`.
2. **`target_titles` can't be edited on `/tailor/profiles` (`backend/app/api/forge.py:578–581`)**:
   - Currently sync only derives `target_titles` from `[prof.basics.headline] + [w.title for w in prof.work]`.
   - **Fix**: Add an editable `target_titles: list[str]` field on `VerifiedCareerProfile` so the 15% title-match weight works as accurately as it did on the old `/resume` page.
3. **Sync & re-scoring are manual**:
   - Saving or importing a profile on `/tailor/profiles` does **not** automatically sync to `ResumeProfile` or re-score open jobs, and `/tailor/profiles` does not yet have a **"Re-score open jobs"** button (unlike `/resume`).

---

### 3. Step-by-Step Plan (Broken into Small Tasks)

#### Step 1 — Remove `/resume` from Navigation & Redirect Old Route
1. In `frontend/src/components/shell/AppShell.tsx`:
   - Remove `{ href: "/resume", label: "Resume Profile", icon: FileText }` from `NAV_ITEMS` (and remove unused `FileText` import if unused).
   - Optionally rename `Verified Profiles` in `FORGE_NAV_ITEMS` (line `39`) to `Resume Profiles` (or keep `Verified Profiles` under Resume Forge) so it’s clearly the single place to manage your resume.
2. Replace `frontend/src/app/resume/page.tsx` with a tiny server-side redirect (`redirect("/tailor/profiles")`) instead of leaving a 404 — or delete the folder completely if you don't want any redirect. (A redirect is safer for bookmarks/links.)
3. Remove the now-unused `ResumeProfile` interface in `frontend/src/lib/types.ts` if nothing else imports it.

#### Step 2 — Upgrade `VerifiedCareerProfile` Schema & Sync Bridge (`backend/app/forge/`)
1. In `backend/app/forge/schemas.py` (and `frontend/src/lib/forge-types.ts`), add optional matching fields to `VerifiedCareerProfile` (with safe defaults so existing profiles don't break):
   - `years_of_experience: float | None = None`
   - `target_titles: list[str] = Field(default_factory=list)`
2. Extract the sync logic in `backend/app/api/forge.py:562–610` into a reusable helper `sync_verified_profile_to_autojobs(db, profile, owner_id)` that:
   - Uses `prof.years_of_experience` if set (falling back to date-span calculation from `prof.work` instead of `len(prof.work) * 1.5`).
   - Uses `prof.target_titles` if set (falling back to headline + work titles).
3. Add an **"Active for AutoJobs"** concept (or auto-sync on **Import** and **Save** when the profile is the active/selected profile) so you don't forget to click a separate sync button every time you edit your resume.

#### Step 3 — Upgrade `/tailor/profiles` UI (`frontend/src/app/tailor/profiles/page.tsx`)
1. Add editable inputs for **Years of experience** and **Target job titles (comma-separated)** in the profile editor card.
2. Add a **"Re-score open jobs"** button in the header actions (calling `POST /api/v1/resume/rescore`) right next to **Save profile**, or automatically trigger re-scoring when syncing to AutoJobs.
3. Show a clear status badge on whichever profile is currently synced/active for AutoJobs 65% job matching.

#### Step 4 — Verify Nothing Broke
1. Run `npm run build` / `vitest` in `frontend/` to confirm zero broken imports or routes.
2. Run `pytest` in `backend/` to confirm `test_hardening.py` and `test_forge_api.py` still pass.
3. Test the full flow: visit `/resume` (redirects to `/tailor/profiles`) → import or edit profile → verify it updates AutoJobs matching and re-scores open jobs.

---

> **Note:** I’m still in **Ask mode**, so I haven’t modified any files. Switch to **Agent mode** whenever you’re ready and tell me if you want me to implement **Steps 1–3** (and whether you prefer `/resume` to **redirect** to `/tailor/profiles` or be **deleted completely**).

---

**User**

and properly match tailors to scrape jobs proeplry new tailor like , Learn, understand, and analyze deeply, breaking tasks into smaller steps

---

**Cursor**

I dug into `frontend/src/app/tailor/new/page.tsx`, `backend/app/api/forge.py`, `backend/app/forge/matcher.py`, `backend/app/forge/jd_normalizer.py`, and `backend/app/api/jobs.py`. Here is the deep analysis of why **scraped jobs** and **New Tailoring (`/tailor/new`)** don’t fit together cleanly yet — plus the exact step-by-step plan to connect them properly.

---

### 1. Deep Analysis: 5 Concrete Gaps Between Scraped Jobs & `/tailor/new`

1. **No scraped-job picker inside `/tailor/new` (`frontend/src/app/tailor/new/page.tsx:45–116`)**
   - Right now `/tailor/new` only pre-fills a scraped job if you arrive with `?jobId=123` from `/jobs/[id]`.
   - If you open **New Tailoring** directly from the sidebar, you only get a blank manual paste form — you cannot browse/search your scraped `≥ 65%` eligible jobs, see their match score, or pick one in 1 click.

2. **Backend `_resolve_inputs` ignores `job_posting_id` (`backend/app/api/forge.py:683–694`)**
   - `CreateRunRequest` accepts `job_posting_id`, and `TailoringRunModel` stores it, **but `_resolve_inputs()` never loads the `JobPosting` row from PostgreSQL**.
   - Instead, it relies entirely on whatever text the frontend sent in `raw_jd`, `company`, `title`, and `source_url` — throwing away structured fields the scraper already extracted (`locations_json`, `work_mode`, `experience_text`, `required_skills_json`, `preferred_skills_json`, and the `JobMatch` breakdown).
   - Also, an automated Celery worker (or API caller) should be able to start a tailoring run with **just `{ job_posting_id, profile_id }`** without manually sending `raw_jd`.

3. **Two different skill synonym dictionaries cause mismatched scoring**
   - AutoJobs matcher (`backend/app/services/matching_service.py:15–58`) has **36 skill synonym groups** (`fastapi`, `django`, `react`, `redis`, `kafka`, `docker`, `grpc`, `rag`, `pytorch`, etc.).
   - ResumeForge matcher (`backend/app/forge/matcher.py:16–29`) only has **12 synonym groups**.
   - Result: a scraped job can match at `≥ 65%` in AutoJobs, then ResumeForge fails to recognize synonyms like `REST API` / `Node.js` / `React.js` / `AWS EKS` and marks them as missing gaps.

4. **Bug in `preview-eval` (`backend/app/api/forge.py:757–759`)**
   ```python
   initial_eval = await evaluate_sde2(
       client, "initial", prof, analysis, plan, prof.basics.summary
   )
   ```
   - `api_preview_eval` passes **only `prof.basics.summary`** instead of `render_plain_resume_text(baseline)` (unlike `pipeline.py:121`). That means when you click **Preview evaluation** on `/tailor/new`, the evaluator doesn't even see your work experience or project bullets.

5. **`/jobs` API doesn't expose tailoring status (`backend/app/api/jobs.py:29–105`)**
   - `GET /api/v1/jobs` returns the latest `JobMatch` score, but not whether a `TailoringRunModel` already exists for that `job_posting_id` (`run_id`, `run_status`, `coverage_score`, `pdf_ready`).
   - Because of this, you can't filter scraped jobs by **"Matched ≥ 65% & Not Yet Tailored"** or prevent duplicate tailoring runs on the same job.

---

### 2. Step-by-Step Plan (Broken into Small Tasks)

#### Step 1 — Make `job_posting_id` a First-Class Input in Backend Forge (`backend/app/api/forge.py`)
1. In `_resolve_inputs()`:
   - If `req.job_posting_id` is provided, load `JobPosting` (with `company` and latest `JobMatch`) from PostgreSQL.
   - Auto-fill `company`, `title`, `source_url`, `location`, and `raw_jd` from the DB row whenever the request leaves them blank.
   - Enrich `raw_jd` (or `JobPostingInput`) with structured scraped metadata (`locations_json`, `work_mode`, `experience_text`, `required_skills_json`, `preferred_skills_json`) so `analyze_jd` gets clean context even when the scraped prose is messy.
   - Return a clear `400` if the scraped job has a missing/too-short description (`< 50` chars) unless the user provided an override `raw_jd`.
2. Fix the bug in `api_preview_eval` (`forge.py:758`) to pass `render_plain_resume_text(baseline)` instead of `prof.basics.summary`.
3. Add a duplicate-run guard (or `force_new: bool = False`) so calling `/runs/start` for the same `(job_posting_id, profile_id)` warns or reuses an active `running` run instead of spawning duplicates.

#### Step 2 — Unify Skill Synonyms Between AutoJobs & ResumeForge
1. Create a single shared skill-synonym module (e.g., `backend/app/services/skill_taxonomy.py`) used by both:
   - `backend/app/services/matching_service.py` (the 65% scraped-job scorer)
   - `backend/app/forge/matcher.py` (the ResumeForge 3-bucket skill classifier & validator)
2. Now a skill matched during scraping is guaranteed to be recognized identically during tailoring and coverage scoring.

#### Step 3 — Expose Tailoring Status on `GET /api/v1/jobs` (`backend/app/api/jobs.py`)
1. Join the latest `TailoringRunModel` per `job_posting_id` (using the same `row_number()` window pattern already used for `latest_match_sq` at lines `45–66`).
2. Add optional query param `tailored: Literal["all", "tailored", "untailored"] = "all"` so the UI can query:
   - **"Eligible scraped jobs ≥ 65% not yet tailored"** (`status=open&location_eligibility=eligible&min_score=65&tailored=untailored&sort_by=score&sort_dir=desc`).
3. Return `latest_tailoring_run: { run_id, run_status, coverage_score, quality_score, factual_status } | null` on each `JobListItem`.

#### Step 4 — Upgrade `/tailor/new` Into a Scraped-Job-First Workspace (`frontend/src/app/tailor/new/page.tsx`)
1. Add a **"Select from Scraped Jobs (≥ 65% match)"** panel at the top of `/tailor/new` (alongside a **"Manual / Paste JD"** tab):
   - Fetches top `open`, `eligible`, `min_score=65` jobs sorted by match score descending.
   - Shows company, title, location, **AutoJobs Match %**, matched/missing skills preview, and whether it's already tailored.
   - Clicking a job immediately binds `job_posting_id` and populates company, title, URL, and JD — plus shows a warning if the scraped JD is short/incomplete.
2. Default the profile selector to the active/synced `VerifiedCareerProfile` (from `/tailor/profiles`) so you can go from **pick scraped job → Preview / Start Tailoring** in 2 clicks.
3. Show the existing AutoJobs match breakdown (`Skills`, `Responsibilities`, `Experience`, `Title`, `Blockers`) side-by-side with ResumeForge's `Preview evaluation` so both scores make complete sense together.

#### Step 5 — Wire 1-Click & Auto-Tailoring from `/jobs` and `process_tasks.py`
1. On `/jobs` (`frontend/src/app/jobs/page.tsx`): add a **Tailoring** column showing either a **Tailor** button (links to `/tailor/new?jobId=...`) or a **View Resume** / status pill (`Running`, `Ready · 86%`) linking directly to `/tailor/runs/[id]`.
2. In `backend/app/workers/process_tasks.py`: once Step 1 is in place, auto-tailoring a `≥ 65%` scraped job becomes a clean 1-line Celery dispatch (`tailor_job_posting.delay(job.id)`) because the Forge pipeline can now load everything directly from `job_posting_id` + the active `VerifiedCareerProfile`.

---

> **Note:** I’m still in **Ask mode**, so no files have been modified. When you’re ready to build this, switch to **Agent mode** and we can execute these in order (starting with retiring `/resume` → `/tailor/profiles` + fixing `job_posting_id` in Forge + upgrading `/tailor/new`).

---

**User**

/tailor/history page where you more then 65% job sorce jobs proeprly create resume tailor  history proeprly , Learn, understand, and analyze deeply, breaking tasks into

---

**Cursor**

I analyzed `frontend/src/app/tailor/history/page.tsx` and `backend/app/api/forge.py:701–743` (`GET /api/v1/forge/runs`). Right now `/tailor/history` is a very basic flat list of manual runs — it doesn’t connect well to your **`≥ 65%` matched scraped jobs**, doesn’t show **job match scores**, doesn’t let you **download PDFs or retry failed runs** from the history table, and doesn’t show **which `≥ 65%` jobs still need a tailored resume**.

---

### 1. Deep Analysis: What’s Missing on `/tailor/history` Today

1. **No AutoJobs Match Score (`≥ 65%`) or Job Context on Runs (`backend/app/api/forge.py:701–743`)**
   - `GET /api/v1/forge/runs` only reads `TailoringRunModel` and returns `coverage`, `quality`, `factual_status`, and `job_posting_id`.
   - It does **not** join `JobMatch` or `JobPosting`, so `/tailor/history` cannot show:
     - The original **AutoJobs Match %** (e.g., `78.5%`)
     - Whether the job is **open vs. closed**
     - Direct **Apply URL**
     - Whether the run was **auto-generated (≥ 65% pipeline)** vs. **manual**.

2. **No Visibility into `≥ 65%` Matched Jobs Waiting to Be Tailored**
   - On `/tailor/history`, you only see runs that were already started. If 12 scraped jobs scored `≥ 65%` today and 3 of them haven’t been tailored yet (or failed), you have no queue/tab on `/tailor/history` to see them and click **Tailor now** (or **Tailor all ≥ 65%**).

3. **Missing Quick Actions & Execution State**
   - `frontend/src/app/tailor/history/page.tsx:161–230` shows `Cov`, `Qual`, `factual_status`, application status dropdown, and Delete — but:
     - **Failed runs** don’t show their `error_message` or a **Retry** button.
     - **Running runs** don’t auto-poll or show live stage progress (`Stage 2/4`).
     - **Completed runs** don’t have a 1-click **Download Clean PDF** / **Download .tex** button or **Apply** link — you have to open each run page one by one.
     - **No `run_status` filter** (`running` / `completed` / `failed`), no **Auto vs. Manual** filter, and no **score threshold filter** (`≥ 65%`, `≥ 80%`).

4. **No `trigger_source` or `pdf_ready` Metadata on `TailoringRunModel` (`backend/app/models/forge.py`)**
   - The DB model doesn’t record `trigger_source` (`auto_match` vs `manual`) or whether `resume.clean.pdf` actually compiled on disk, so `/tailor/history` can’t tell if a PDF is ready to download without checking the filesystem.

---

### 2. Step-by-Step Plan (Broken into Small Tasks)

#### Step 1 — Enrich `TailoringRunModel` & `GET /api/v1/forge/runs` (`backend/`)
1. Add lightweight fields to `TailoringRunModel` (via Alembic migration):
   - `trigger_source: str` (`"auto_65"` | `"manual"`)
   - `match_score_snapshot: float | None` (the AutoJobs match score at tailoring time, e.g., `74.2`)
   - `pdf_ready: bool` (set `True` only when `resume.clean.pdf` actually compiles)
2. Update `GET /api/v1/forge/runs` (`backend/app/api/forge.py:701`) to:
   - Left-join `JobPosting` (and latest `JobMatch` if `match_score_snapshot` is null) so each run item returns:
     - `job_match_score`, `job_status` (`open`/`closed`), `apply_url`, `locations`, `trigger_source`, `pdf_ready`, `error_message`, `current_stage`.
   - Support filters: `run_status` (`running` / `completed` / `failed`), `min_match_score` (e.g., `65`), `trigger_source` (`auto_65` / `manual`), and `status` (`Saved` / `Applied` / `Interview` / `Offer` / `Rejected`).
   - Return summary KPIs in the same response: `total_runs`, `completed_count`, `running_count`, `failed_count`, `applied_count`, `pending_65_jobs_count`.

#### Step 2 — Add a Batch / One-Click Tailor Endpoint for `≥ 65%` Jobs
1. Add `POST /api/v1/forge/runs/tailor-matched` (or `POST /api/v1/forge/runs/retry/{run_id}`):
   - Given a `job_posting_id` (or a list of `≥ 65%` untailored eligible jobs), queues them onto the `forge` Celery queue using the active `VerifiedCareerProfile` (skipping jobs that already have a `running` or `completed` run).
   - Add `POST /api/v1/forge/runs/{run_id}/retry` to cleanly re-run a `failed` tailoring run.

#### Step 3 — Upgrade `/tailor/history` Into a Two-Tab Command Center (`frontend/src/app/tailor/history/page.tsx`)
1. **Top KPI strip**:
   - `Matched ≥ 65% (Untailored)` • `Running` • `PDF Ready` • `Applied` • `Failed`
2. **Two tabs**:
   - **Tab 1: Tailored Resumes History** (all runs, with filters for Search, Application Status, Run Status, and `≥ 65% Scraped Only` toggle):
     - Each row shows:
       - Role + Company + `Job #ID` pill + `Auto ≥65%` / `Manual` badge
       - **AutoJobs Match %** badge (e.g. `78%`) alongside **Forge Coverage %**, **Quality**, and **Factual (`PASS`)**
       - Live stage indicator when `run_status === "running"` (with auto-refresh every 5s while any run is active)
       - Inline error tooltip + **Retry** button when `run_status === "failed"`
       - **1-click actions**: **Open Workbench**, **Download Clean PDF** (when `pdf_ready`), **Apply** (external link), Application Status selector, Delete.
   - **Tab 2: Ready to Tailor (≥ 65% Matched Jobs)**:
     - Lists `open`, `eligible`, `min_score=65`, `tailored=untailored` scraped jobs sorted by match score descending.
     - Each row has a **1-click "Tailor Resume"** button (starts background run immediately without re-pasting anything) plus a top **"Tailor top N jobs"** batch action.

#### Step 4 — Keep `/tailor` Dashboard & `/jobs` in Sync
1. Update `/tailor` (`frontend/src/app/tailor/page.tsx`) to link straight into `/tailor/history?tab=ready` for untailored `≥ 65%` jobs and show accurate PDF-ready counts.
2. When a run finishes (either auto-triggered by `process_tasks.py` or triggered from `/tailor/history`), both `/tailor/history` and `/jobs/[id]` automatically reflect the new tailored resume and PDF download link.

---

> **Note:** I’m still in **Ask mode**, so I haven’t made any code changes. Whenever you’re ready, switch to **Agent mode** and I can implement this end-to-end across all four pieces we mapped out:
> 1. **Retire `/resume` → `/tailor/profiles`** (with `years_of_experience`, `target_titles`, auto-sync, and Re-score)
> 2. **Fix PDF compilation (`tectonic`) + shared Docker volume**
> 3. **Connect scraped `≥ 65%` jobs properly to `/tailor/new` & background auto-tailor worker**
> 4. **Upgrade `/tailor/history`** with `≥ 65%` match scores, PDF downloads, retry, and the "Ready to Tailor (≥ 65%)" queue.

---

**User**

/resume related code and file and /tailor/profiles page remove it and /resume will be now /tailor/profiles proeprly , Learn, understand, and analyze deeply, breaking tasks into smaller steps

---

**Cursor**

Got it — you want **one single `/resume` route** powered by the **Verified Career Profiles** UI (what is currently `/tailor/profiles`), with the old `/resume` UI code removed and `/tailor/profiles` removed.

I traced every reference across `frontend/`, `backend/`, and `tests/`. Here is the deep analysis and the exact step-by-step breakdown so nothing breaks.

---

### 1. Deep Analysis: What’s Safe to Remove vs. What Has Hidden Backend Dependencies

#### Frontend (clean & straightforward)
- **Replace** `frontend/src/app/resume/page.tsx`: delete the old `ResumeProfile` form/version code and move the Verified Career Profiles page (currently in `frontend/src/app/tailor/profiles/page.tsx`) here.
- **Delete** `frontend/src/app/tailor/profiles/page.tsx` (and the empty `profiles/` folder).
- **Update links & navigation**:
  - `frontend/src/components/shell/AppShell.tsx:30` — keep `{ href: "/resume", label: "Resume Profile", icon: FileText }` in `NAV_ITEMS`.
  - `frontend/src/components/shell/AppShell.tsx:39` — remove `{ href: "/tailor/profiles", label: "Verified Profiles", icon: UserCheck, exact: false }` from `FORGE_NAV_ITEMS` (and remove unused `UserCheck` import).
  - `frontend/src/app/tailor/page.tsx:70` — change `href="/tailor/profiles"` → `href="/resume"`.
  - `frontend/src/lib/types.ts:117` — remove unused `export interface ResumeProfile`.

#### Backend (important hidden dependencies!)
Do **not** blindly delete `backend/app/services/resume_service.py` or the `ResumeProfile` DB table — four critical things depend on them:
1. **ResumeForge PDF/DOCX parsing depends on `resume_service.py`**:
   - `backend/app/forge/profile_parser.py:20` imports `extract_text_from_upload` and `parse_resume_text` from `app.services.resume_service`.
2. **Job matching & DB foreign keys depend on `ResumeProfile`**:
   - `JobMatch.resume_profile_id` (`backend/app/models/matching.py:82`) has a foreign key to `resume_profiles.id`.
   - `backend/app/workers/process_tasks.py:20` and `backend/app/services/matching_service.py:324` score scraped jobs using `get_active_resume(db)`.
   - `backend/app/cli.py:21` and 4 test files (`conftest.py`, `test_notifications.py`, `test_hardening.py`, `test_full_table_sorting.py`) use `ResumeProfile` / `ensure_default_resume`.
3. **Settings page still calls `/api/v1/resume/rescore`**:
   - `frontend/src/app/settings/page.tsx:128` calls `POST /api/v1/resume/rescore` to re-score open jobs.

**The clean architecture:**
- **Frontend**: Only `/resume` exists (using `/api/v1/forge/profiles/*`), and `/tailor/profiles` is completely gone.
- **Backend**: `VerifiedCareerProfileModel` is the single user-facing source of truth; whenever you **import, save, or activate** a profile on `/resume`, the backend **automatically syncs** it into `ResumeProfile` behind the scenes (preserving `JobMatch` foreign keys and `matching_service.py`) and lets you trigger **Re-score open jobs** right from `/resume`.

---

### 2. Step-by-Step Plan (Broken into Small Tasks)

#### Step 1 — Move `/tailor/profiles` → `/resume` & Remove Old UI
1. Move the contents of `frontend/src/app/tailor/profiles/page.tsx` into `frontend/src/app/resume/page.tsx` (replacing all the old `/api/v1/resume/*` code).
2. Delete `frontend/src/app/tailor/profiles/page.tsx` (and the `profiles` directory).
3. Update `frontend/src/components/shell/AppShell.tsx`:
   - Keep `/resume` in `NAV_ITEMS` (as the single **Resume** / **Resume Profile** entry).
   - Remove `/tailor/profiles` from `FORGE_NAV_ITEMS` and clean up unused `UserCheck` icon import.
4. Update `frontend/src/app/tailor/page.tsx:70` to link to `/resume` instead of `/tailor/profiles`.
5. Delete the unused `ResumeProfile` interface in `frontend/src/lib/types.ts:117–129`.

#### Step 2 — Upgrade the New `/resume` Page So Nothing Is Lost From the Old `/resume`
1. Add the two matching fields that the old `/resume` page had onto `VerifiedCareerProfile` (`backend/app/forge/schemas.py` + `frontend/src/lib/forge-types.ts`):
   - `years_of_experience: float | None = None`
   - `target_titles: list[str] = Field(default_factory=list)`
2. Render inputs for **Years of experience** and **Target job titles** in the new `/resume` editor.
3. Add a **"Re-score open jobs"** button in the `/resume` header actions (calling `POST /api/v1/resume/rescore`).

#### Step 3 — Auto-Sync `/resume` (Verified Profile) → AutoJobs 65% Matcher
1. Extract the sync logic in `backend/app/api/forge.py:562–610` into a helper `sync_verified_profile_to_autojobs(db, prof, owner_id)` that uses the real `years_of_experience` (instead of `len(prof.work) * 1.5`) and `target_titles`.
2. Call that sync helper automatically when a profile is **imported** (`POST /api/v1/forge/profiles/import` & `import-pdf`) or **saved** (`PUT /api/v1/forge/profiles/{id}`), so editing your resume on `/resume` immediately keeps the 65% job matcher up to date without needing a manual "Sync to AutoJobs" click.

#### Step 4 — Optional Backend API Cleanup
- **Recommended (safest)**: Keep `backend/app/services/resume_service.py`, `ResumeProfile` model, and `POST /api/v1/resume/rescore` intact so `profile_parser.py`, `JobMatch` foreign keys, `settings/page.tsx`, and `test_hardening.py` all stay green.
- **If you also want to remove legacy `/api/v1/resume` CRUD endpoints** (`GET /versions`, `POST ""`, `POST /upload`, `POST /{id}/activate` in `backend/app/api/resume.py`): keep only `POST /api/v1/resume/rescore` (or move it to `/api/v1/jobs/rescore` and update `settings/page.tsx:128`) and update `backend/tests/test_hardening.py:266–285` to test `/api/v1/forge/profiles/*` instead.

#### Step 5 — Verify Everything
1. Run `npm run build` and `npm test` in `frontend/` to confirm zero broken routes, imports, or types.
2. Run `pytest` in `backend/` to confirm all matcher, forge, and hardening tests pass.
3. Manual check: open `/resume` → import or edit profile → confirm it saves, auto-syncs to the 65% matcher, and `/tailor/profiles` is gone from the sidebar and routes.

---

> **Note:** I’m still in **Ask mode**, so no files have been changed. Switch to **Agent mode** whenever you’re ready and tell me if you want me to implement **Steps 1–3** (and whether you also want **Step 4's** legacy backend CRUD cleanup).

---

**User**

DOM Path: div.min-h-.creen flex bg-[var(--canva.)] text-[var(--ink)] > div.flex-1 flex flex-col min-w-0 > main.flex-1 p-4 .m:p-8 max-w-7xl w-full mx-auto min-w-0 > div.grid grid-col.-1 lg:grid-col.-3 gap-6 item.-.tart > section.bg-[var(--.urface)] rounded-[var(--radiu.-lg)] border border-[var(--border)] .hadow-[0_1px_2px_rgba(20,22,25,0.03)] lg:col-.pan-2 > form.p-6 .pace-y-5
Position: top=192px, left=482px, width=801px, height=668px
HTML Element: <form class="p-6 space-y-5" data-cursor-element-id="cursor-el-1">Verified career profile No saved profiles — upload a resume below Candidate name Or upload a fresh PDF / DOCX / TXT resume to parse and save as a new profile Upload resume Company Role title Job URL (</form>  here also take jobs deatails from scratch jobs proeprly , Learn, understand, and analyze deeply, breaking tasks into smaller steps

---

**Cursor**

I inspected the exact form you selected (`frontend/src/app/tailor/new/page.tsx:254–418`). Right now, that form only supports **manual typing/pasting** for `Company`, `Role title`, `Job URL`, and `Job description` — it has **no scraped-job picker**, and even when pre-filled via `?jobId=...` (lines `97–111`), it drops half of the scraped job’s structured data.

Here is the deep analysis of what’s happening inside that form and the step-by-step plan to pull scraped job details cleanly.

---

### 1. Deep Analysis of `<form>` in `frontend/src/app/tailor/new/page.tsx`

1. **`linkedJobId` is locked to URL query params (`lines 45–46`)**:
   - `const linkedJobId = linkedJobIdParam ? Number(linkedJobIdParam) : null;`
   - Because it’s not stored in component state (`selectedJobId`), you cannot pick or switch scraped jobs directly inside the form.

2. **No scraped-job selector inside the form (`lines 325–376`)**:
   - You only see blank `Company`, `Role title`, `Job URL`, and `Job description` fields.
   - To tailor for a scraped job, you have to leave `/tailor/new`, go to `/jobs`, open a job, and click **Tailor resume**.

3. **Scraped metadata is thrown away on prefill (`lines 99–106`)**:
   ```ts
   setCompany(job.company_name || "");
   setTitle(job.title || "");
   setSourceUrl(job.apply_url || "");
   setRawJD(job.description || "");
   ```
   - `GET /api/v1/jobs/{id}` (`JobDetail`) already returns:
     - `locations_json`, `work_mode`, `experience_text`
     - `required_skills_json`, `preferred_skills_json`
     - `latest_match` (`total_score`, `matched_skills_json`, `missing_skills_json`, `mandatory_blockers_json`)
   - None of those are shown in the form or appended to the JD context when `job.description` is brief or unstructured.

4. **Empty/short scraped descriptions aren’t caught early**:
   - If a scraped job has an empty or short `description` (`< 50` chars), the form silently puts an empty string in `rawJD` and only errors later when you click submit.

5. **Backend `_resolve_inputs()` (`backend/app/api/forge.py:683–694`) doesn’t read `JobPosting` from DB**:
   - Even though `buildPayload()` sends `job_posting_id`, the backend never queries `JobPosting` to pull canonical fields or attach scraped skills/location/experience context.

---

### 2. Step-by-Step Plan (Broken into Small Tasks)

#### Step 1 — Add Scraped-Job State & Picker Inside the Form (`frontend/src/app/tailor/new/page.tsx`)
1. Replace read-only `linkedJobId` with state:
   - `selectedJobId: number | null` (initialized from `?jobId=...` if present)
   - `selectedJobDetail: JobDetail | null`
   - `scrapedJobs: JobListItem[]` + `jobSearch: string` + `onlyHighMatch: boolean` (default `true` → `min_score=65`, `status=open`, `location_eligibility=eligible`)
2. Add a **"Pick from scraped jobs"** selector block right above the `Company / Role title / Job URL` grid (lines `324–325`):
   - Toggle between **`≥ 65% Matched Jobs`** (default) and **`All Open Jobs`**, plus a quick search input.
   - Dropdown / selectable list showing: **`[78%] Company — Role Title (Location · Work Mode)`**.
   - A **Clear selection** button to switch back to manual/pasted JD entry.

#### Step 2 — Properly Hydrate Full Scraped Job Details on Selection
1. When a scraped job is selected (either from the new picker or via `?jobId=`):
   - Fetch `GET /api/v1/jobs/{id}` (`JobDetail`).
   - Populate `company`, `title`, `sourceUrl` (`apply_url || job_url`), and `rawJD`.
   - If `job.description` is sparse but structured fields exist (`required_skills_json`, `preferred_skills_json`, `experience_text`, `locations_json`), format a clean structured header/footer into `rawJD` (or show a warning banner if `description` is `< 100` chars so you know to verify/paste the full JD).
2. Render a compact **Scraped Job Snapshot** strip right under the picker showing:
   - **AutoJobs Match %** badge (`latest_match.total_score`)
   - **Location & Work Mode** + **Experience**
   - **Matched skills** vs. **Missing skills** (and any `mandatory_blockers`)
   - Quick link to **View Job `/jobs/{id}`** and **Open Apply URL**.
3. Reset `preview` and `answers` whenever the selected scraped job changes so stale Loop B questions from a previous job are never submitted.

#### Step 3 — Keep Form & URL in Sync
1. Update `buildPayload()` (`lines 146–160`) to send `job_posting_id: selectedJobId`.
2. When the user manually edits `company`/`title`/`rawJD` after clearing a scraped job, keep `job_posting_id: null` so manual runs aren’t mis-linked to an old job.
3. Also show a direct link to **`/resume`** next to the `Verified career profile` dropdown when `profiles.length === 0` (currently says *"No saved profiles — upload a resume below"*).

#### Step 4 — Upgrade Backend `_resolve_inputs` (`backend/app/api/forge.py`)
1. When `req.job_posting_id` is passed:
   - Load `JobPosting` (with `company` and latest `JobMatch`) from PostgreSQL.
   - Backfill any missing `company`, `title`, `source_url`, `location`, or `raw_jd` from the DB record.
   - Pass structured scraped signals (`required_skills_json`, `preferred_skills_json`, `experience_text`, `locations_json`) into the normalized `JobPostingInput` so `analyze_jd` gets the complete scraped job details every time.
2. Fix `api_preview_eval` (`forge.py:758`) to pass `render_plain_resume_text(baseline)` instead of `prof.basics.summary`.

#### Step 5 — Verify End-to-End
1. Open `/tailor/new` directly (without `?jobId`) → pick a `≥ 65%` scraped job from the dropdown → verify Company, Role title, URL, JD, and AutoJobs match summary populate automatically.
2. Click **Preview eval & Loop B** → verify baseline score + clarification questions reflect the full resume & full scraped JD.
3. Click **Generate tailored resume** → verify the created run is linked to `job_posting_id` and appears properly in `/tailor/history` and `/jobs/{id}`.

---

> **Note:** I’m still in **Ask mode**, so no files have been modified. Switch to **Agent mode** whenever you’re ready and we can implement this cleanly step by step.

---

**User**

/tailor page transfer to all page contents to / page proeperly , Learn, understand, and analyze deeply, breaking tasks into smaller steps

---

**Cursor**

I read both `frontend/src/app/page.tsx` (Overview) and `frontend/src/app/tailor/page.tsx` (Forge Dashboard), plus checked all references to `/tailor` across `frontend/src`. Combining them into **`/`** makes the app much cleaner — right now you have two separate "home dashboards" that belong together.

---

### 1. Deep Analysis: What Lives on `/` vs. `/tailor` Today

#### Current `/` (`frontend/src/app/page.tsx`)
- **Header actions**: `Refresh` button
- **Worker Health Telemetry banner**: Monitor worker + Process & notify worker status + heartbeat timestamp
- **6 Monitoring KPIs** (`grid-cols-3`): Active companies, Open jobs stored, Location-eligible, **65%+ matches**, Alerts sent (24h), Failing sources
- **2-Column Activity**:
  - Left: **Top matched jobs** (top 8 by score)
  - Right: **Recent monitoring runs** (latest 8 polls)

#### Current `/tailor` (`frontend/src/app/tailor/page.tsx`)
- **Header actions**: `Verified profiles` (→ will be `/resume`) + `New tailoring` (`/tailor/new`)
- **Grounding Policy & Quick Start**:
  - Left (`lg:col-span-2`): Hero card with quick links (`Start new tailoring`, `Pick from monitored jobs`, `View all runs`)
  - Right (`lg:col-span-1`): **Grounding policy active** card + live runtime info (`Model: ...`, `LaTeX: ...`)
- **4 Forge KPIs** (`grid-cols-4`): Tailoring runs, Avg requirement coverage, Avg resume quality, Verified bullets (across N profiles)
- **Recent tailoring runs** card (latest 8 runs with `Cov`, `Qual`, `PASS/REVIEW_REQUIRED`, and link to `/tailor/runs/[id]` or `/thinking`)

#### References to `/tailor`
- Only `frontend/src/components/shell/AppShell.tsx:37` (`{ href: "/tailor", label: "Forge Dashboard", icon: FileCode2, exact: true }`). No other page links to `/tailor` directly.

---

### 2. How to Merge Them Properly (Without Making `/` Cluttered)

If we simply paste `/tailor` below `/`, you’ll end up with **10 KPI cards** and duplicate hero/CTA noise. Instead, structure `/` as **one unified AutoJobs + Resume Forge Command Center** with resilient parallel loading (so if Forge fails or has no LLM configured, Monitoring still loads, and vice versa):

1. **Header (`AppShell`)**:
   - Title: `Overview`
   - Subtitle: `24/7 career-page monitoring, 65%+ job matching, and grounded resume tailoring`
   - Actions: `Resume profiles` (`/resume`), `New tailoring` (`/tailor/new`), and `Refresh` (reloads both Monitoring and Forge data together).
2. **System Health & Runtime Strip** (single unified bar):
   - Monitor worker + Process/Notify worker status + Heartbeat (from `/api/v1/monitoring/overview`)
   - Active LLM Model + LaTeX compiler status (from `/api/v1/forge/health`) — immediately tells you if PDF compilation or LLM is misconfigured.
3. **Monitoring KPIs (6 cards)** + **Resume Forge KPIs (4 cards)** clearly grouped (or compact 2-row section with subtle section labels: *Job Monitoring* and *Resume Forge*).
4. **Main 2-Column Workspace**:
   - **Left**: `Top matched jobs` (≥ 65% roles, with quick link to `/jobs/[id]` + quick tailor action)
   - **Right**: `Recent tailoring runs` (latest 8 runs with `Cov`, `Qual`, `factual_status`, live link to `/tailor/runs/[id]` or `/thinking`, and `All runs` → `/tailor/history`)
5. **Bottom 2-Column Operations Row**:
   - **Left**: `Recent monitoring runs` (latest 8 career-page polls)
   - **Right**: `Resume Forge Grounding & Quick Actions` (compact version of the Grounding Policy card: zero fabrication rules, Loop A max 2 passes, Review vs. Clean PDF, plus quick links to `/tailor/new`, `/resume`, `/tailor/history`).

---

### 3. Step-by-Step Plan (Broken into Small Tasks)

#### Step 1 — Upgrade Data Fetching on `/` (`frontend/src/app/page.tsx`)
1. Expand `load()` to fetch all 6 endpoints in parallel using `Promise.allSettled` (or `.catch(() => null)` on Forge calls so a Forge error never breaks Monitoring):
   - `/api/v1/monitoring/overview`
   - `/api/v1/jobs?limit=8&sort_by=score`
   - `/api/v1/monitoring/runs?limit=8`
   - `forgeApi.listRuns()`
   - `forgeApi.listProfiles()`
   - `forgeApi.health()`
2. Compute the 4 Forge metrics (`totalRuns`, `avgCoverage`, `avgQuality`, `verifiedBullets`) directly in `OverviewPage`.

#### Step 2 — Transfer All `/tailor` Sections into `/` (`frontend/src/app/page.tsx`)
1. Add header actions: `Resume profiles` (links to `/resume`), `New tailoring` (`/tailor/new`), and `Refresh`.
2. Add the **Resume Forge KPI strip** (4 cards: Tailoring runs, Avg requirement coverage, Avg resume quality, Verified bullets).
3. Add the **Recent tailoring runs** card (with `Cov`, `Qual`, `factual_status` badges, `/thinking` routing for `running` runs, and empty state CTA to `/tailor/new`).
4. Add the **Grounding policy & runtime** card (`Model`, `LaTeX` compiler status, 3 policy bullets, and quick action links to `/tailor/new`, `/jobs`, `/tailor/history`).

#### Step 3 — Clean Up `/tailor` Route & Sidebar Navigation
1. In `frontend/src/components/shell/AppShell.tsx`:
   - Remove `{ href: "/tailor", label: "Forge Dashboard", icon: FileCode2, exact: true }` from `FORGE_NAV_ITEMS` (and remove unused `FileCode2` import).
   - Combined with your earlier `/resume` change, `FORGE_NAV_ITEMS` becomes super clean:
     - `New Tailoring` (`/tailor/new`)
     - `Tailored Runs` (`/tailor/history`)
   - And `NAV_ITEMS` has `Overview` (`/`), `Jobs` (`/jobs`), `Companies` (`/companies`), `Resume Profile` (`/resume`), `Monitoring`, `Notifications`, `Settings`.
2. In `frontend/src/app/tailor/page.tsx`:
   - Either replace it with a 3-line server redirect (`redirect("/")`) so old bookmarks to `/tailor` don’t 404, **or** delete `frontend/src/app/tailor/page.tsx` completely (keeping `/tailor/new`, `/tailor/history`, and `/tailor/runs/[id]`).

#### Step 4 — Verify Everything
1. Run `npm run build` and `npm test` in `frontend/` to confirm zero TypeScript, import, or Next.js route errors.
2. Check `/` in the browser:
   - Refresh button updates both Monitoring and Forge cards.
   - All `/tailor` content (Grounding policy, Model/LaTeX status, 4 Forge KPIs, Recent tailoring runs) renders cleanly on `/`.
   - Sidebar has no redundant `Forge Dashboard` or `Verified Profiles` links.

---

> **Note:** I’m still in **Ask mode**, so no files have been modified yet. Whenever you’re ready to start building all of these changes, switch to **Agent mode** and I can implement them in order!

