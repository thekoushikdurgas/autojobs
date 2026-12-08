# Design Spec: AutoJobs Mail Intelligence & Outreach Referral Engine

**Date:** 2026-12-09  
**Status:** Approved baseline for implementation  
**Target Codebases:** `backend/` (FastAPI, SQLAlchemy 2.0 async, Alembic, Celery/Redis), `frontend/` (Next.js 15 App Router, TypeScript, Tailwind CSS v4), `docker-compose*.yml`

---

## 1. Purpose & Reconciled Decisions

This specification reconciles the 18 design documents in `docs/outreach-docs/` with the actual `Autojobs` codebase and locks in the confirmed product decisions:

1. **Gmail Integration (V1)**: Per-user Gmail App Password (`imap.gmail.com:993` SSL + `smtp.gmail.com:465/587`) behind a `MailProviderAdapter` interface (future-ready for Gmail OAuth 2.0 without schema rework).
2. **Tenancy & RBAC**: Strictly per-user `owner_id -> admin_users.id` isolation matching existing `Autojobs` models (`resume_profiles`, `tailoring_runs`, `user_settings`), while `companies`, `company_domains`, and `job_postings` act as a shared catalog. Any authenticated user can connect their own Gmail account, manage their contacts/suppressions, and explicitly authorize automatic sending for their own campaigns.
3. **Contact Eligibility & Multi-Job Deduplication**:
   - User-supplied / CSV-imported employee contacts start as `eligibility_status = "verified"` and are campaign-eligible.
   - Corporate contacts auto-discovered from IMAP headers (`From`, `To`, `CC`, `Reply-To`) enter `eligibility_status = "pending_review"` and are never auto-emailed until promoted/confirmed by the user.
   - Within a configurable per-recipient cooldown window (default 30 days), each eligible contact receives at most 1 active referral outreach targeting the **single highest-scoring qualifying job** (`>= 65%`, `<= 30 days` old, `status == "open"`) across all connected Gmail accounts of that user.
4. **Bounded Sync & Attachments (`t3.micro` Safe)**:
   - Initial IMAP sync pulls headers and capped text/sanitized HTML bodies for the last `90` days (configurable `30 / 90 / 365 / all`) across `INBOX` and `[Gmail]/Sent Mail`.
   - Incremental UID/UIDVALIDITY sync runs every 10 minutes via Celery Beat (no long-lived `IMAP IDLE` threads inside the `320 MB` worker).
   - Inbound attachment metadata is stored in PostgreSQL and fetched on demand; outbound referral emails can optionally attach the matching ResumeForge `resume.clean.pdf` from `FORGE_DATA_DIR`.
5. **Job Referral Rules**:
   - Job eligibility: `JobPosting.status == "open"`, `COALESCE(source_published_at, first_seen_at) >= now - 30 days`, `location_eligibility == "eligible"` (configurable per campaign), and `JobMatch.total_score >= 65.0`.
   - Weekly discovery (`7` days default) under a DB row lock while active; fixed expiry (`expires_at = started_at + 30 days`) never extended by new discoveries; history preserved after expiry.
   - Conditional, thread-aware automated follow-ups (default Day 7, Day 14, optional Day 21) that send via `In-Reply-To`/`References` in the original thread and stop immediately on reply, bounce, unsubscribe/objection, suppression, job closure, pause, cancellation, or expiry.
   - Both `manual_approval` and explicitly `authorized_automatic` (or `both`) sending modes are supported, with an authoritative deterministic `OutreachPolicyEngine` executed at validation and immediately prior to SMTP transmission.

---

## 2. Existing Codebase Audit & Mandatory Safeguards

1. **Fix `purge_expired_jobs` (`backend/app/services/maintenance_service.py`)**:
   - `JobPosting.status` uses `"open"` and `"closed"`, while `purge_expired_jobs` currently deletes `JobPosting.status != "active"` (accidentally matching `"open"` postings older than 30 days). Update to `JobPosting.status == "closed"`.
   - Outreach history tables (`referral_campaign_job_matches`, `outreach_recipients`, `outreach_messages`, `outreach_outcomes`) store snapshot metadata (`job_title_snapshot`, `company_name_snapshot`, `job_url_snapshot`) and use `ON DELETE SET NULL` for `job_posting_id` so historical records survive cleanup.
2. **Secret Redaction (`backend/app/logging_config.py`)**:
   - Reuse Fernet encryption (`_encrypt_secret` / `_decrypt_secret`) from `backend/app/services/settings_service.py` for `email_accounts.encrypted_credential`.
   - Extend `redact_secrets()` so SMTP/IMAP credentials and `AUTH PLAIN`/`AUTH LOGIN` base64 strings never leak to logs, errors, or UI responses.
3. **LLM Integration (`backend/app/forge/llm_client.py`)**:
   - Reuse `resolve_model_from_db`, `OpenAICompatibleClient`, and `MockLLMClient` for AI email personalization and reply intent classification. Untrusted external email bodies, headers, and job descriptions must be delimited and never treated as instructions.

---

## 3. Architecture & Package Layout

### Backend (`backend/app/`)
- `app/mail/`:
  - `models.py` — `CompanyDomain`, `EmailAccount`, `EmailSyncState`, `EmailThread`, `EmailMessage`, `EmailParticipant`, `EmailAttachment`, `EmailJobAssociation`
  - `adapters.py` — `MailProviderAdapter` protocol + `GmailImapSmtpAdapter` (injectable IMAP/SMTP clients for deterministic testing)
  - `parser.py` — RFC 5322 address/domain/header extraction (`From/To/CC/BCC/Reply-To/Return-Path`), bounce detection, HTML sanitization & truncation, public/ATS domain exclusion
  - `sync_service.py` — bounded initial + incremental UID/UIDVALIDITY sync, `Message-ID` deduplication, thread reconstruction, domain/contact/job intelligence linking
  - `send_service.py` — pre-send `Message-ID` generation, SMTP send, `[Gmail]/Sent Mail` IMAP append, Sent-folder timeout reconciliation
  - `api.py` — `/api/v1/email/*` endpoints
- `app/outreach/`:
  - `models.py` — `Contact`, `ContactEmail`, `OutreachSuppression`, `OutreachCampaign`, `OutreachCampaignCompany`, `ReferralCampaignJobMatch`, `OutreachRecipient`, `OutreachMessage`, `OutreachFollowup`, `OutreachApproval`, `OutreachOutcome`, `OutreachCampaignRun`, `OutreachIdempotency`, `OutreachAuditLog`
  - `policy_engine.py` — deterministic `OutreachPolicyEngine` validating ownership, mailbox health, suppression, cross-account deduplication, cooldown, daily rate limit, job eligibility, campaign expiry, and explicit send authorization
  - `contact_service.py` — canonical contact normalization, CSV/manual employee import, IMAP-discovered promotion/rejection, suppression management
  - `campaign_service.py` — campaign CRUD, lifecycle transitions, explicit auto-send authorization & revocation
  - `referral_engine.py` — weekly discovery runner (`SELECT ... FOR UPDATE`), 65%/30d matching against `JobMatch`/`ResumeProfile`, top-job-per-contact pairing, expiry enforcement
  - `personalizer.py` — `OpenAICompatibleClient` + deterministic fallback template drafter with fact references and claim checks
  - `reply_classifier.py` — `ReplyIntelligence` classifier (`positive`, `referral_offered`, `info_requested`, `redirect`, `no_opportunity`, `rejection`, `objection`, `unsubscribe`, `ooo`, `unclear`) + auto-stop / auto-suppress / human-review routing
  - `followup_engine.py` — conditional thread-aware follow-up scheduler and pre-send stop-condition gate
  - `api.py` — `/api/v1/outreach/*` endpoints
- `app/workers/outreach_tasks.py`:
  - Celery tasks on queue `outreach`: `sync_due_email_accounts`, `run_due_outreach_campaigns`, `execute_outreach_campaign_discovery`, `deliver_outreach_message`, `process_due_followups`, `expire_due_campaigns`.
  - Beat entries in `celery_app.py`: 10-min IMAP sync, 15-min campaign/follow-up/expiry sweep.
  - `docker-compose.yml` and `docker-compose.prod.yml` updated to include `outreach` in worker queues (`-Q monitor,process,notify,forge,outreach`) with zero additional containers on `t3.micro`.

### Frontend (`frontend/src/`)
- Update `AppShell.tsx` with an `Outreach` navigation group (`Overview`, `Campaigns`, `People & Contacts`, `Inbox`, `Follow-ups & Approvals`) matching Warm Paper & Signal Teal tokens.
- New routes:
  - `/outreach` — KPI overview, active campaigns, pending approvals, replies needing review, follow-ups due, mailbox health
  - `/outreach/campaigns`, `/outreach/campaigns/new`, `/outreach/campaigns/[id]` — multi-type & Job Referral Campaign builder, 65%/30d match explorer, recipient review, draft studio, individual/batch approvals, auto-send authorization/revocation, analytics
  - `/outreach/people` — verified employee contacts, CSV import, IMAP-discovered Pending Review queue, suppressions, and relationship timeline
  - `/outreach/inbox` — Gmail-style conversation threads, reply intent badges, unresolved email-to-company/job review queue, outcome recording
  - `/outreach/followups` — scheduled, awaiting approval, cancelled, blocked, and failed follow-ups
- Enhance existing pages:
  - `/settings` — Gmail App Password account management (connect, verify IMAP+SMTP, sync window, sync now, pause/remove)
  - `/companies/[id]` — Company Domains & Employee Contacts panel
  - `/jobs/[id]` — "Create Referral Outreach" quick action & existing outreach status badge

---

## 4. State Machines & Idempotency

- **Campaign**: `draft -> active <-> paused -> completed | expired | cancelled` (`completed`, `expired`, `cancelled` are terminal).
- **Message**: `draft -> validating -> needs_approval -> approved -> queued -> sending -> sent` (`blocked`, `retry_pending`, `failed`, `bounced`, `cancelled`).
- **Follow-up**: `planned -> due -> validating -> needs_approval -> queued -> sent` (`cancelled`, `blocked`, `expired`, `failed`).
- **Idempotency Keys**:
  - Campaign discovery run: `discovery:{campaign_id}:{run_slot}`
  - Initial outreach send: `initial:{owner_id}:{campaign_type}:{normalized_email}:{job_posting_id or 'none'}` plus cross-account cooldown enforcement
  - Follow-up step: `followup:{recipient_id}:{sequence_step}`
  - Delivery execution lock: atomic `UPDATE ... WHERE status IN ('approved', 'queued')` / `SELECT ... FOR UPDATE SKIP LOCKED` on PostgreSQL.

---

## 5. Verification Strategy

1. **Backend Unit & Integration Tests (`pytest`)**:
   - Phase 0: `purge_expired_jobs` status fix, secret redaction, domain extraction.
   - Phase 1: Mocked IMAP/SMTP sync, UID/UIDVALIDITY tracking, `Message-ID` dedup, Sent-folder append & timeout reconciliation, encryption isolation.
   - Phase 2: `From/To/CC/BCC/Reply-To` header extraction, public/ATS domain exclusion, `imap_discovered` vs `user_supplied` eligibility, suppression enforcement.
   - Phase 3: `OutreachPolicyEngine` blocks, cross-account duplicate prevention, concurrent send lock, manual vs authorized auto-send, revocation.
   - Phase 4: Frozen-clock tests for 64.99% vs 65%, 30d vs 31d job age, weekly cadence, fixed `expires_at = started_at + 30d`, top-job-per-contact cooldown.
   - Phase 5: Reply intent classification (including prompt-injection resistance & opt-out detection), auto-cancel follow-ups on reply/bounce/unsubscribe/job-closed/expiry, same-thread `In-Reply-To`/`References` headers.
   - Phase 6: Multi-campaign types (`networking`, `warm_outreach`, `cold_outreach`, `business_partnership`) and full cross-user (`owner_id`) API isolation tests.
2. **Alembic Migration Verification**: Reversible `upgrade` / `downgrade` covering all new tables cleanly alongside SQLite test compatibility.
3. **Frontend Verification (`tsc --noEmit`, `eslint`, `vitest`, `next build`)**: Unit/component tests covering Outreach overview, campaign builder, approvals, people pending-review promotion, inbox thread review, and settings Gmail account management.
