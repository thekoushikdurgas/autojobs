Understood, drafting it cleanly.

from pathlib import Path

content = r"""# AutoJobs v1 — Product Requirements Document (PRD)

**Version:** 1.0
**Status:** Initial requirements baseline
**Date:** 27 November 2026
**Product type:** Personal, self-hosted career-page monitoring and job-matching platform
**Owner:** Single administrator

---

## 1. Product summary

AutoJobs is a standalone, rule-based career-page monitoring system. The administrator supplies companies and career-page sources. AutoJobs continuously monitors those sources, discovers job postings, stores every discovered job in PostgreSQL, applies location filters, compares eligible job descriptions with the administrator's resume, and sends qualifying alerts to Telegram.

AutoJobs is **not an AI agent**. Its core workflow is implemented with source-specific extraction adapters, deterministic filtering, configurable weighted matching, persistent workers, and event-driven processing after job discovery.

The system runs on the administrator's own 24/7 server and is accessible through a custom domain protected by authentication.

## 2. Product goals

1. Monitor company career pages continuously, 24 hours a day, 7 days a week.
2. Begin with NVIDIA and Google and support expansion to approximately 200 companies.
3. Save all discovered jobs before applying user-specific filters.
4. Identify new jobs, updates, closures, and reposts while preserving history.
5. Filter job locations independently from resume-match scoring.
6. Calculate an explainable resume-to-job match score.
7. Send Telegram notifications for eligible jobs with a score of at least 65%.
8. Provide a secure web dashboard for company, job, monitoring, matching, and notification management.
9. Recover from worker or network failures without silently losing discovered jobs or queued notifications.

## 3. Non-goals for v1

- Autonomous job applications or submitting resumes to employers.
- AI-agent decision-making or autonomous browsing beyond configured source extraction.
- Multi-user accounts in the initial release.
- Guaranteed instantaneous discovery from career pages that do not provide webhooks or push events.
- Monitoring private job boards that require unauthorized access or bypass access controls.
- A full applicant-tracking system for managing interviews and offers.

## 4. Users and access

### V1 user
- One administrator.
- Can log in to the dashboard.
- Can add, edit, pause, and remove company sources.
- Can upload CSV or JSON company lists.
- Can manage resume profile, location filters, match threshold, and monitoring settings.
- Can view jobs, match explanations, worker health, and notification history.

### Future compatibility
Database design should allow multi-user ownership in a later version, but v1 authentication and dashboard are single-administrator.

## 5. Confirmed product decisions

| Area | Decision |
|---|---|
| Monitoring | Persistent 24/7 service |
| Initial companies | NVIDIA and Google |
| Expansion | Approximately 200 companies |
| Company management | Manual entry and CSV/JSON import |
| Company/job storage | PostgreSQL |
| Job retention | Store all discovered jobs, including filtered-out jobs |
| Location scope | Jobs in India plus worldwide remote jobs |
| Location processing | Separate filter, before resume scoring |
| Resume match threshold | 65% |
| Matching method | Explainable weighted algorithm |
| Repost behavior | Preserve history and alert again for qualifying reposts |
| Notifications | Telegram |
| Notification content | Company, title, location/work mode, match score, matched/missing skills, experience requirements, apply link, and repost/first-seen context |
| Dashboard | Web dashboard on custom domain |
| Access security | HTTPS and username/password authentication |
| Administrator count | Single admin in v1 |
| Monitoring cadence | Same configured interval for all companies |
| Failure handling | Persistent workers, retries, recovery, health monitoring |

## 6. Functional requirements

### FR-01 — Company source management
The system shall allow the administrator to:
- Add a company manually.
- Store company name, career URL, source type, source configuration, enabled/paused status, and monitoring metadata.
- Edit or disable a company.
- Import company records from CSV or JSON.
- Validate required fields and report invalid rows without discarding valid rows.
- Prevent duplicate company/source records where possible.

Each company source shall use a modular adapter. Adapter types may include supported public API/JSON feeds, HTML extraction, or browser automation where required and permitted by the source.

### FR-02 — Continuous monitoring
The system shall:
- Run as a persistent service on the user's server.
- Check all enabled companies using the same configurable monitoring interval.
- Distribute requests over time to avoid synchronized request bursts.
- Maintain last-attempt and last-success timestamps.
- Continue monitoring other companies when one source fails.
- Respect source terms, robots/access policies, rate limits, and retry guidance.
- Use exponential backoff and jitter for transient failures.

**Important constraint:** “24/7” means the service remains active and checks continuously according to the configured polling cadence. A new job can only be discovered when the source exposes it and the next successful check occurs. Zero-delay discovery cannot be guaranteed for ordinary career pages without push/webhook support.

### FR-03 — Job extraction and normalization
For every discovered posting, normalize and store, where available:
- Company reference
- Source job identifier
- Job title
- Full job description
- Location(s)
- Work mode (onsite, hybrid, remote, unknown)
- Employment type
- Experience requirements
- Required and preferred skills
- Original job URL and application URL
- Source publication date
- First-seen timestamp
- Last-seen timestamp
- Current status
- Source-specific raw metadata needed for debugging

Missing fields shall remain unknown/null rather than being fabricated.

### FR-04 — Store before filtering
Every successfully discovered job shall be persisted before location filtering or resume matching. Jobs that fail location criteria or score below the notification threshold shall remain searchable in the database.

### FR-05 — Location filtering
Initial location policy:
- Include jobs located in India.
- Include worldwide remote jobs.
- Exclude non-India onsite/hybrid jobs by default.
- Allow the administrator to configure location rules later.

Location is a hard eligibility filter and shall not contribute to the resume match score.

If location or work mode is ambiguous, mark it as unknown and apply a configurable policy; the initial default should be to retain the job in the database and mark it for review rather than silently treating it as eligible.

### FR-06 — Resume profile
The system shall support a resume profile used for matching. The profile may contain:
- Resume file or extracted resume text
- Skills and technology terms
- Work history and experience duration
- Role history and responsibilities
- Education
- Preferred job families

The initial profile is based on the user's supplied resume and known engineering experience. The administrator must be able to update the resume/profile. The system shall retain profile version information so scores can be associated with the profile version used.

### FR-07 — Resume-to-job matching
For location-eligible jobs, calculate a score from 0 to 100 using these initial weights:

| Component | Weight |
|---|---:|
| Technical skills | 35% |
| Job responsibilities | 30% |
| Experience level | 20% |
| Job title similarity | 15% |
| **Total** | **100%** |

Formula:

`match_score = 0.35 * skills_score + 0.30 * responsibilities_score + 0.20 * experience_score + 0.15 * title_score`

Each component is a normalized score from 0 to 100. Location shall not be included.

Matching should account for synonyms and related terminology where practical, but the score must be explainable. Store component scores, matched skills, missing/weak skills, and any detected mandatory requirement gaps.

The initial 65% threshold is configurable. Scores are estimates of alignment, not a guarantee of qualification or hiring outcome. The weights should be calibrated against administrator feedback after use.

### FR-08 — Notification eligibility
A Telegram alert is eligible when:
1. The job passes the configured location filter.
2. The job has a match score greater than or equal to 65%.
3. The event is new or qualifies as a genuine repost according to repost rules.
4. An alert for that posting event has not already been successfully sent.

The system shall store low-scoring and location-filtered jobs but not notify by default.

### FR-09 — Repost and change detection
The system shall distinguish:
- New posting
- Existing posting seen again
- Material job-description update
- Job closed/removed
- Repost/new posting event

Use source job IDs where stable. When IDs are missing or change across reposts, use normalized URL, title/company/location, and description fingerprints as supporting signals. Matching heuristics must avoid merging distinct positions solely because their titles are similar.

For a genuine repost:
- Preserve prior posting/event history.
- Create a new posting event or repost record.
- Recalculate the match score.
- Send another Telegram alert if the job passes filters and threshold.

For a material update to an existing posting, update the current record and preserve a snapshot. Notification behavior for material updates should be configurable; default v1 behavior is to avoid sending a duplicate alert unless the update materially changes eligibility or match score.

### FR-10 — Telegram notifications
The system shall use the administrator's Telegram bot token stored as a server secret. The token must never be displayed in logs or dashboard responses.

Each notification should include:
- Company name
- Job title
- Location and work mode
- Resume match percentage
- Matching skills
- Missing or weak skills
- Experience requirements
- Direct job/application link
- First-seen or repost context/date, when known

Notification delivery shall be logged. Failed deliveries shall be retried with bounded backoff and shall not create duplicate successful alerts.

### FR-11 — Dashboard
The dashboard shall provide:
- Overview of companies, discovered jobs, eligible jobs, and recent alerts.
- Company list and company detail pages.
- Manual company creation/edit/pause.
- CSV/JSON import with validation feedback.
- Job search, filtering, sorting, and detail view.
- Resume profile and version management.
- Match score breakdown and skill-gap explanation.
- Monitoring status, last check, last success, errors, and worker health.
- Telegram notification delivery history.
- Settings for location policy, threshold, and global monitoring interval.

### FR-12 — Authentication and security
The dashboard shall:
- Be served on the administrator's custom domain.
- Use HTTPS.
- Require username/password login.
- Disable public registration in v1.
- Store password hashes using a suitable password hashing algorithm.
- Use secure, HttpOnly, SameSite cookies or equivalent secure session handling.
- Apply login rate limiting and session expiration.
- Keep PostgreSQL and internal worker services off the public internet.
- Store credentials and bot tokens in environment secrets/secret management, not source code.
- Validate and sanitize uploaded CSV/JSON data.

## 7. Non-functional requirements

### Reliability
- Workers should restart automatically after crashes.
- Job discovery and notification processing should be recoverable after process restart.
- Use a durable queue or database-backed event/outbox pattern.
- Prevent concurrent duplicate processing with database constraints/locking.
- Provide health checks and structured logs.

### Performance and scalability
- Initial deployment supports NVIDIA and Google.
- Architecture should scale to approximately 200 companies through a controlled worker pool.
- One slow or unavailable source must not block all other sources.
- Database indexes should support company, job ID, status, first-seen date, location, and match-score queries.

### Maintainability
- Use a shared adapter interface for career sources.
- Keep company-specific extraction logic isolated.
- Include unit tests for normalization, deduplication, location filtering, scoring, and repost detection.
- Include integration tests for PostgreSQL and Telegram delivery.
- Provide documentation for adding a new company adapter.

### Observability
Track:
- Monitoring run start/end and duration
- Request outcome and source errors
- Jobs discovered/inserted/updated
- Matching outcomes
- Notifications queued/sent/failed
- Worker heartbeat and last successful check

## 8. Suggested data model

Core tables:
- `admin_users`
- `companies`
- `company_sources`
- `job_postings`
- `job_snapshots`
- `job_events` (new, update, close, repost)
- `resume_profiles`
- `job_matches`
- `notification_outbox`
- `notification_logs`
- `monitoring_runs`
- `app_settings`

Recommended constraints:
- Unique company/source key.
- Unique source job identifier within a source when available.
- Idempotency key for each notification event.
- Foreign keys for company/job/profile relationships.
- Store timestamps in UTC; render in the administrator's timezone (Asia/Kolkata initially).

## 9. Proposed technical stack

Initial recommendation:
- Python for source adapters and worker logic.
- FastAPI for dashboard backend/API.
- PostgreSQL for durable storage.
- SQLAlchemy and Alembic for ORM/migrations.
- HTTPX and BeautifulSoup for HTTP/HTML sources.
- Playwright only for sources that require browser rendering.
- A database-backed queue/outbox or a durable task queue for processing.
- Telegram Bot API for notifications.
- Docker Compose for deployment.
- Nginx or equivalent reverse proxy with TLS.
- Frontend framework to be selected during implementation; dashboard must be responsive for mobile and desktop.

The exact queue technology and frontend framework remain implementation decisions, not yet user-confirmed requirements.

## 10. Initial deployment

Deploy on the user's 24/7 Ubuntu server using containers:
- Web/API service
- Monitoring worker service
- Job-processing worker service
- PostgreSQL
- Reverse proxy/TLS

Use persistent database volumes, automated backups, restart policies, health checks, and documented restore steps.

## 11. MVP acceptance criteria

V1 is accepted when:

1. Administrator can log in securely through the configured domain.
2. Administrator can add NVIDIA and Google as company sources.
3. Administrator can manually add a company and import companies from CSV/JSON.
4. Monitoring services remain active and recover from restart.
5. A successful source check extracts and stores jobs in PostgreSQL.
6. All discovered jobs are stored before filtering.
7. India and worldwide remote location rules work as specified.
8. Match score is calculated using the agreed weights and excludes location.
9. The score breakdown and matched/missing skills are visible.
10. Jobs at or above 65% and passing location rules generate Telegram alerts.
11. Duplicate alerts are prevented.
12. A qualifying repost can generate a new alert while retaining history.
13. Dashboard shows jobs, companies, monitoring health, and notification outcomes.
14. Telegram failures are logged and retried.
15. Secrets are not committed to source control or exposed in logs.
16. Tests cover scoring, location filtering, deduplication, repost detection, and notification idempotency.

## 12. Risks and constraints

- Career pages may change markup or APIs; adapters need monitoring and maintenance.
- Some sources may rate-limit or restrict automated access. Respect source policies and use conservative request behavior.
- Polling cannot guarantee immediate detection. Actual discovery latency depends on the source's publication behavior, polling cadence, and successful requests.
- Resume matching can produce false positives/negatives. Scores should be explainable and adjustable.
- Job IDs and URLs may change during reposts; repost detection is heuristic when source identifiers are unstable.
- Telegram delivery depends on Telegram API availability and correct bot configuration.

## 13. Open implementation decisions

These are not blockers to the product definition, but must be finalized during implementation:
- Exact global monitoring interval and source-specific backoff.
- Dashboard frontend framework.
- Durable queue implementation.
- Resume file formats and parsing library.
- Policy for jobs with unknown location/work mode.
- Re-notification rules for material job-description changes.
- Backup retention and operational alert channel for server failures.

## 14. V1 delivery phases

### Phase 1 — Foundation
- Repository, configuration, Docker Compose
- PostgreSQL schema and migrations
- Admin authentication
- Company management and CSV/JSON import

### Phase 2 — Monitoring
- Shared source adapter interface
- NVIDIA and Google adapters
- Continuous workers and monitoring-run records
- Job normalization and database persistence

### Phase 3 — Filtering and matching
- Location policy
- Resume profile storage/extraction
- Weighted match algorithm
- Match explanations and threshold settings

### Phase 4 — Notifications and history
- Telegram integration
- Notification outbox/retries
- Deduplication and repost tracking
- Job snapshots and status history

### Phase 5 — Dashboard and production hardening
- Overview, company/job pages, monitoring status
- Health checks, logs, backups, recovery
- Tests, deployment guide, and acceptance verification

---

## 15. Final product definition

AutoJobs v1 is a secure, single-administrator, self-hosted job discovery platform that continuously monitors configured company career pages, stores every discovered posting in PostgreSQL, filters for India-based and worldwide remote opportunities, calculates an explainable resume match score excluding location, and sends Telegram alerts for eligible new jobs or qualifying reposts at or above a configurable 65% threshold. It includes a responsive authenticated dashboard, company management through manual entry and CSV/JSON import, persistent monitoring workers, job history, notification logging, and recovery mechanisms designed for expansion from two initial companies to approximately 200.
"""

path = Path("/mnt/data/AutoJobs_v1_PRD.md")
path.write_text(content, encoding="utf-8")
print(f"Created: {path}\nSize: {path.stat().st_size:,} bytes")

Here's a clear PRD draft for AutoJobs v1 based on our decisions. Product Name: AutoJobs. Goal: automatically monitor NVIDIA, Google, and eventually 200+ companies' career pages, filter for India and worldwide remote roles, match against your resume, and send Telegram alerts 24/7. Core requirements: 1. Persistent monitoring service running continuously on your server. 2. PostgreSQL as the source of truth. 3. Manual company entry plus CSV/JSON import. 4. Location filter first, then resume matching without location weighted. 5. Match threshold at 65 percent, configurable. 6. Telegram notifications including company, title, location, match percentage, missing skills, experience, apply link, and repost date. 7. Dashboard accessible through your domain with secure login, plus company and job views. 8. Continuous monitoring, reliable processing, and automatic recovery if the service restarts. Acceptance criteria for MVP: monitor NVIDIA and Google, store all jobs, filter locations, compute match, notify at 65 percent or higher, and show results in a secure dashboard plus Telegram. Next step after you approve this PRD, we'll start the initial codebase with NVIDIA and Google adapters, database schema, and Telegram notifications.

[Download the AutoJobs v1 Product Requirements Document (PRD)](sandbox:/mnt/data/AutoJobs_v1_PRD.md)

The document includes the complete project description, functional and non-functional requirements, database design, architecture, monitoring workflow, resume matching algorithm, Telegram notifications, dashboard requirements, security, deployment plan, and MVP acceptance criteria.
