# AutoJobs Mail Intelligence & Outreach Referral Engine — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the complete `app/mail` and `app/outreach` backend domains, Alembic migrations, Celery scheduled workers, Next.js Outreach UI pages, and end-to-end automated tests in `Autojobs`.

**Architecture:** Modular monolith extensions inside `backend/app/mail/` (IMAP/SMTP adapter, UID sync, Sent-folder reconciliation, domain/job header extraction) and `backend/app/outreach/` (contacts, suppressions, deterministic `OutreachPolicyEngine`, `JOB_REFERRAL` weekly/30-day/65% engine, thread-aware conditional follow-ups, `OpenAICompatibleClient` personalization & reply classifier, audit logs), exposed via `/api/v1/email/*` and `/api/v1/outreach/*`, scheduled on Celery Beat (`outreach` queue), and rendered in Next.js under `/outreach/*` using Warm Paper & Signal Teal primitives.

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2.0 async, Alembic, Celery + Redis, stdlib `imaplib`/`smtplib`/`email`, `cryptography` (Fernet), Next.js 15 App Router, TypeScript, Tailwind CSS v4, Vitest, Pytest.

## Global Constraints

- Reuse `admin_users` (`owner_id` isolation), `companies`, `company_sources`, `job_postings` (`status="open"|"closed"`), `resume_profiles`, `job_matches`, `tailoring_runs`, `settings_service._encrypt_secret`/`_decrypt_secret`, and `app/forge/llm_client.py` (`OpenAICompatibleClient` / `MockLLMClient`).
- All Outreach/Mail tables use `Integer` auto-increment PKs and `owner_id -> admin_users.id ON DELETE CASCADE` (except shared `company_domains`).
- Never return App Passwords/credentials in API responses, logs, or LLM prompts; redact secrets via `logging_config.redact_secrets`.
- Never execute live IMAP/SMTP network calls or real emails in automated tests; mock adapters/clients cleanly.
- Fit inside `docker-compose.prod.yml` `t3.micro` memory limits (no extra containers; periodic UID sync instead of persistent IDLE threads).

---

## Task Breakdown

### Task 1 (Phase 0): Core Safeguards, Secret Redaction & `company_domains`
- **Files:**
  - Modify: `backend/app/services/maintenance_service.py` (fix `purge_expired_jobs` filter `JobPosting.status == "closed"`)
  - Modify: `backend/app/logging_config.py` (extend `redact_secrets` for IMAP/SMTP `AUTH` strings and credentials)
  - Create: `backend/app/mail/__init__.py`, `backend/app/mail/models.py` (`CompanyDomain`, `EmailAccount`, `EmailSyncState`, `EmailThread`, `EmailMessage`, `EmailParticipant`, `EmailAttachment`, `EmailJobAssociation`)
  - Create: `backend/app/mail/parser.py` (email/domain normalization, public/ATS domain exclusion, RFC header/participant parsing, bounce detection, safe HTML/text cleanup)
  - Test: `backend/tests/test_outreach_phase0_mail_parser.py`

### Task 2 (Phase 1): Gmail App Password Adapter, Bounded IMAP Sync & Idempotent SMTP Send
- **Files:**
  - Create: `backend/app/mail/adapters.py` (`MailProviderAdapter` protocol + `GmailImapSmtpAdapter` for `imap.gmail.com:993` and `smtp.gmail.com:465/587`)
  - Create: `backend/app/mail/sync_service.py` (connect/test/disconnect accounts, bounded `sync_window_days` initial sync + UID/UIDVALIDITY incremental sync across `INBOX` & `[Gmail]/Sent Mail`, `Message-ID` deduplication, thread reconstruction, attachment metadata + on-demand fetch)
  - Create: `backend/app/mail/send_service.py` (deterministic `rfc_message_id` pre-generation, SMTP send, `[Gmail]/Sent Mail` IMAP append, Sent-folder timeout reconciliation, optional PDF attachment)
  - Test: `backend/tests/test_mail_sync_and_send.py`

### Task 3 (Phase 2): People, Suppressions & Email-to-Company/Job Intelligence
- **Files:**
  - Create: `backend/app/outreach/__init__.py`, `backend/app/outreach/models.py` (all `outreach_*`, `contacts`, `contact_emails`, `referral_campaign_job_matches` ORM models)
  - Modify: `backend/app/models/__init__.py` (register mail & outreach models in `Base.metadata`)
  - Create: `backend/app/mail/intelligence_service.py` (header `From/To/CC/BCC/Reply-To` -> `company_domains` discovery, `imap_discovered` `pending_review` contact creation, job REQ-ID / title association + ambiguous review queue)
  - Create: `backend/app/outreach/contact_service.py` (manual/CSV user-supplied contact import -> `verified`, promote/reject `imap_discovered` contacts, contact timeline, `outreach_suppressions` CRUD & enforcement)
  - Test: `backend/tests/test_contacts_and_intelligence.py`

### Task 4 (Phase 3): Deterministic `OutreachPolicyEngine`, Campaign Lifecycle, Personalizer & Idempotent Send Execution
- **Files:**
  - Create: `backend/app/outreach/policy_engine.py` (`OutreachPolicyEngine` checking ownership, mailbox health, suppression, cross-account duplicate lock, per-contact cooldown, daily limits, job age/match/open, campaign active & `< expires_at`, manual approval hash vs unrevoked auto-send authorization)
  - Create: `backend/app/outreach/campaign_service.py` (CRUD, lifecycle transitions, explicit auto-send authorization & revocation, audit logger)
  - Create: `backend/app/outreach/personalizer.py` (`OpenAICompatibleClient` + deterministic fallback template drafter with untrusted-input delimiters and verified-fact claim warnings)
  - Create: `backend/app/outreach/delivery_service.py` (claim & lock approved/queued messages, pre-send policy revalidation, invoke `send_service`, persist `Message-ID`/thread/Sent state, handle timeout reconciliation)
  - Test: `backend/tests/test_policy_and_delivery.py`

### Task 5 (Phase 4 & 5): Job Referral Weekly/30-Day Engine, Thread-Aware Follow-Ups & Reply Intelligence
- **Files:**
  - Create: `backend/app/outreach/referral_engine.py` (locked weekly discovery, `expires_at = started_at + 30d` enforcement, `status == "open"` + `COALESCE(source_published_at, first_seen_at) >= now - 30d` + `JobMatch >= 65%`, top-job-per-contact cooldown pairing, `referral_campaign_job_matches`)
  - Create: `backend/app/outreach/followup_engine.py` (configurable Day 7/14/21 conditional sequence, same-thread `In-Reply-To`/`References` drafting, immediate cancellation on reply/bounce/opt-out/job-closed/pause/expiry)
  - Create: `backend/app/outreach/reply_classifier.py` (`ReplyIntelligence` via `OpenAICompatibleClient` + deterministic rule fallback, auto-suppress on `unsubscribe`/`objection`/`hard_bounce`, human review for `unclear`, `outreach_outcomes` extraction)
  - Hook: `sync_service.py` -> triggers `reply_classifier` + `followup_engine.cancel_for_reply_or_bounce` when inbound reply matches tracked `email_thread_id`
  - Test: `backend/tests/test_referral_followup_and_replies.py`

### Task 6 (API, Alembic Migration & Celery Workers)
- **Files:**
  - Create: `backend/alembic/versions/0006_mail_and_outreach_tables.py` (clean reversible upgrade/downgrade for all new tables and indexes)
  - Create: `backend/app/mail/schemas.py`, `backend/app/mail/api.py` (`/api/v1/email/*`)
  - Create: `backend/app/outreach/schemas.py`, `backend/app/outreach/api.py` (`/api/v1/outreach/*`)
  - Modify: `backend/app/main.py` (include `email_router` and `outreach_router`)
  - Create: `backend/app/workers/outreach_tasks.py` (`sync_due_email_accounts`, `run_due_outreach_campaigns`, `deliver_outreach_message`, `process_due_followups`, `expire_due_campaigns`)
  - Modify: `backend/app/workers/celery_app.py` (add `"outreach"` queue & Beat schedules)
  - Modify: `docker-compose.yml`, `docker-compose.prod.yml` (add `outreach` to worker `-Q`)
  - Test: `backend/tests/test_outreach_api_and_isolation.py`

### Task 7 (Frontend Next.js Outreach Workspace & Existing Page Integrations)
- **Files:**
  - Modify: `frontend/src/lib/types.ts` (Mail & Outreach TypeScript interfaces)
  - Create: `frontend/src/lib/outreach-api.ts` (typed wrappers over `apiFetch`)
  - Modify: `frontend/src/components/shell/AppShell.tsx` (add `Outreach` navigation group + update mobile indicator)
  - Modify: `frontend/src/app/settings/page.tsx` (Gmail App Password connection manager)
  - Modify: `frontend/src/app/companies/[id]/page.tsx` (Company Domains & Employee Contacts panel)
  - Modify: `frontend/src/app/jobs/[id]/page.tsx` ("Start Referral Outreach" quick action)
  - Create: `frontend/src/app/outreach/page.tsx` (Overview dashboard)
  - Create: `frontend/src/app/outreach/campaigns/page.tsx`, `frontend/src/app/outreach/campaigns/new/page.tsx`, `frontend/src/app/outreach/campaigns/[id]/page.tsx`
  - Create: `frontend/src/app/outreach/people/page.tsx`
  - Create: `frontend/src/app/outreach/inbox/page.tsx`
  - Create: `frontend/src/app/outreach/followups/page.tsx`
  - Test: `frontend/src/app/__tests__/outreach.test.tsx`

### Task 8: Full Verification Across Backend, Migrations & Frontend
- Run `backend\.venv\Scripts\ruff.exe check .`
- Run `backend\.venv\Scripts\python.exe -m pytest -v`
- Run `frontend\npm.cmd run typecheck`, `lint`, `test`, and `build` (`ALLOW_LOCAL_BACKEND_BUILD=true`)
- Verify all Alembic revision chain & model registration consistency.
