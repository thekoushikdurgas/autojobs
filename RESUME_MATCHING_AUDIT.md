# Resume Parsing & Matching Engine Audit

**Database Inspected (Read-Only):** `backend/data/backups/20261219_223425/autojobs_backup.sqlite`  
*(Live EC2 PostgreSQL `184.196.137.240:5432` is firewalled from this host; backup DB provides full schema & production snapshot.)*

## 1. Stored Resumes Summary (No PII Exposed)

| User ID | Active `ResumeProfile` | YoE | Raw Text Length | Parsed Skills | Work / Projects | Target Titles | Sections Preserved vs Missed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id=5` (v5, `forge-sync-profile-1795892208997604108.json`) | 3.0 | 6,727 chars | 29 skills (C++, JS, Python, Go, C, React, Next.js, HTML5/CSS3, Python Backend Services, REST APIs, PostgreSQL, Docker, Bamboo, Git/Bash, GoogleTest/LLVM Coverage, LLM API Integration/Function Calling/Prompt Orchestration, Browser APIs, Supabase) | 2 work, 2 projects | `Software Development Engineer II (SDE II)`, `Software Engineer` | **Preserved:** Work bullets, projects, skills, education (1). **Previously missed in sync:** `certifications` (1), `awards` (1), `project.technologies`, and compound skill canonicalization (e.g. `"Python Backend Services"`). |
| 2 | `id=7` (v2, `forge-sync-profile-1795976148648523140.json`) | 4.0 | 4,814 chars | 51 skills (Python, Go, JS, TS, SQL, C, C++, FastAPI, GraphQL, REST, Go/Gin, Django, Flask, Node.js, Express.js, PostgreSQL, MongoDB, MySQL, SQLite, OpenSearch, Redis, AWS/S3/Lambda, Docker, Kubernetes, GCP/BigQuery, LLM integrations, PyTorch, MCP, React/Next.js, HTML5/CSS3/SCSS, Pandas, Power BI, System Design, Microservices) | 3 work, 0 projects | `Software Engineer`, `Backend Engineer`, `AI/ML Engineer`, `Cloud Infrastructure Engineer` | **Preserved:** Work bullets, skills, education (2). **Previously missed in sync:** `certifications` (5), `awards` (2), and taxonomy aliases (`HTML5`, `CSS3`, `Pandas`, `Supabase`). |

## 2. Root Causes Identified in Resume Parsing & Matching

1. **Disconnected upload parser (`backend/app/services/resume_service.py`)**:
   - `parse_resume_text` previously matched only 41 hardcoded `KNOWN_SKILLS`, returned `DEFAULT_INITIAL_RESUME` for `target_titles` and `education`, and defaulted `years_of_experience` to `2.5` unless `"X years of experience"` appeared verbatim.
   - **Fix applied**: Expanded `KNOWN_SKILLS` from `SKILL_SYNONYMS`; added `education`, `target_titles`, expanded action-verb `responsibilities`, and date-range YoE extraction.
2. **Forge-to-AutoJobs sync gaps (`backend/app/api/forge.py`)**:
   - `sync_verified_profile_to_autojobs` dropped `certifications`, `awards`, and `project.technologies` and did not trigger background rescoring or cache invalidation on `/profiles/import`, `/import-pdf`, `/activate`, or `/sync-to-autojobs`.
   - **Fix applied**: Preserved `project.technologies`, `certifications`, and `awards`, and wired `trigger_rescore_and_invalidate_cache(owner_id=user.id)` across all `resume.py` and `forge.py` profile mutation endpoints.
3. **Matching engine gaps (`backend/app/services/skill_taxonomy.py`, `backend/app/services/matching_service.py`)**:
   - `expand_resume_skills` did not canonicalize compound phrases like `"Python Backend Services"` or `"LLM API Integration"`.
   - `SKILL_SYNONYMS` lacked common stack items (`html5`, `css3`, `pandas`, `numpy`, `supabase`, `googletest`, `bamboo`, `bash`, `git`, `langgraph`, `huggingface`, etc.).
   - `MATCH_DESC_MAX_CHARS = 4000` truncated long JDs before Qualifications/Skills sections; `_tokenize` lacked lightweight stemming; `_score_experience` crashed with `TypeError` when `job_max_years` was a string in SQLite/legacy rows (`_coerce_years` added).
   - `api_bulk_rescore_jobs` (`backend/app/api/jobs.py`) omitted `unpossessed_gaps` and did not invalidate `api_cache`.
4. **Missing scores & backfill (`backend/app/workers/process_tasks.py`)**:
   - `51` open eligible jobs for User 1 had no `JobMatch` row (`95.08%` coverage).
   - **Fix applied**: Extended `_recover_pending_jobs_async` to backfill up to 100 `open` + `eligible` jobs missing a `JobMatch` for any active `ResumeProfile`.
5. **Company-level 60+ metrics missing**:
   - Added `compute_company_quality_metrics` in `matching_service.py` and `GET /api/v1/jobs/company-quality-metrics` in `jobs.py`.
