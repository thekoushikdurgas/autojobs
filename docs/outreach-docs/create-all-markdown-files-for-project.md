from pathlib import Path
import zipfile, textwrap, os

base = Path("/mnt/data/thekoushikdurgas_outreach_docs")
base.mkdir(parents=True, exist_ok=True)

docs = {}

docs["README.md"] = r"""# thekoushikdurgas.in — Outreach Documentation Pack

**Status:** Product and technical baseline for implementation
**Scope:** Outreach workspace, including networking, warm outreach, cold outreach, business/partnership outreach, and job-referral campaigns.

## Documents

1. [Outreach PRD](OUTREACH_PRD.md)
2. [Architecture](OUTREACH_ARCHITECTURE.md)
3. [Database design](OUTREACH_DATABASE.md)
4. [API specification](OUTREACH_API.md)
5. [AI agents](OUTREACH_AGENTS.md)
6. [Agent skills](OUTREACH_SKILLS.md)
7. [UI/UX specification](OUTREACH_UI_UX.md)
8. [Security and policy](OUTREACH_SECURITY.md)
9. [Test plan](OUTREACH_TEST_PLAN.md)
10. [Implementation roadmap](OUTREACH_IMPLEMENTATION_ROADMAP.md)

## Product definition

Outreach is the relationship, communication, and opportunity engine of thekoushikdurgas.in. It connects people, companies, jobs, professional relationships, and communication accounts. AI may research, qualify, personalize, and manage proposed actions, while deterministic policy controls, authorization, and audit records govern execution.

**Core principle:** one person, one relationship history, one conversation timeline, multiple campaign purposes.

## Important implementation status

These documents are a repository-independent design baseline created from the project requirements discussed so far. They do **not** claim that the corresponding code, database tables, API routes, Gmail integration, or deployment resources already exist.

Before implementation, inspect the actual monorepo and reconcile:
- Existing canonical company, employee/contact, job, resume, user, workspace, email-account, message, thread, task, and audit models.
- Existing Gmail OAuth, send, reply-sync, and thread-association services.
- Existing RBAC, workspace isolation, AI orchestration, worker infrastructure, migrations, and UI components.
- Current deployment architecture and runtime constraints.

Do not create duplicate canonical records or parallel email-account systems.

## Confirmed product requirements

- Reuse existing companies, employees/contacts, jobs, resumes, connected Gmail accounts, messages, and threads wherever available.
- Support manual approval and explicitly authorized automatic sending.
- Referral jobs must be active, posted within the preceding 30 days, and score at least 65% against the selected resume.
- Referral discovery runs weekly while the campaign is active.
- A referral campaign expires 30 days after its start; new jobs do not reset its expiry.
- Use employee email addresses supplied by the user or already stored in the user's authorized records. Do not silently harvest arbitrary addresses.
- Follow-ups are conditional, thread-aware, and stop on replies, bounces, objections, unsubscribe, suppression, job closure, cancellation, pause, or campaign expiry.
- Do not repeatedly send the initial message to the same recipient for the same job.
- Keep audit history after campaign expiry.

## Suggested technology direction

Consistent with the existing project direction: Next.js + TypeScript, FastAPI, PostgreSQL, SQLAlchemy/Alembic, Redis, and Celery or an equivalent durable worker system. Persistent workers need a worker-capable runtime; do not assume short-lived Lambda execution can host a permanent queue consumer.

## Decision labels

- **Confirmed:** explicitly specified by the user in prior project discussions.
- **Recommended:** proposed default that should be reviewed during repository audit.
- **Open:** requires a product, legal, operational, or infrastructure decision.
"""

docs["OUTREACH_PRD.md"] = r"""# Outreach — Product Requirements Document

**Product:** thekoushikdurgas.in
**Module:** Outreach
**Document status:** V1 product baseline
**Primary users:** Workspace owner and authorized workspace team members

## 1. Product vision

Outreach is the relationship, communication, and opportunity engine of thekoushikdurgas.in platform. It helps users identify relevant people and companies, understand relationship context, discover legitimate reasons to contact them, prepare personalized communications, manage conversations, schedule appropriate follow-ups, and track outcomes.

It is not merely a bulk email sender. It is a relationship-centric system with campaign-specific workflows and policy-controlled execution.

## 2. Goals

1. Maintain a unified contact and relationship history.
2. Connect company intelligence, job opportunities, resumes, contacts, and email conversations.
3. Support networking, warm outreach, cold outreach, business/partnership outreach, and job-referral campaigns.
4. Use AI for research, relevance analysis, drafting, reply classification, and decision support.
5. Reuse existing connected Gmail accounts and email infrastructure.
6. Support both human-approved sending and explicitly authorized automatic sending.
7. Prevent duplicate, inappropriate, or unauthorized communications.
8. Measure meaningful outcomes rather than only message volume.

## 3. Non-goals for initial release

- Circumventing LinkedIn or other platform access controls.
- Scraping private or restricted profile/contact data.
- Sending to every discovered employee without recipient eligibility and authorization.
- Unrestricted autonomous messaging.
- Replacing the platform's canonical contacts, companies, jobs, resumes, or email modules.
- Guaranteeing job referrals or employment outcomes.
- Treating email opens as reliable evidence of interest.

## 4. Users and roles

- **Workspace owner:** configures the workspace, integrations, policies, and automatic-sending authorization.
- **Workspace administrator:** manages members, permissions, and approved operational settings.
- **Campaign manager:** creates campaigns, manages recipients, drafts, and schedules within granted permissions.
- **Approver:** reviews and approves messages or batches.
- **Analyst/read-only member:** views permitted campaigns, conversations, and analytics.
- **AI agents:** propose and prepare actions under scoped permissions; they are not privileged human users and cannot bypass policy enforcement.

Use the existing workspace and RBAC model. Do not invent a parallel identity system.

## 5. Product areas

### 5.1 People and relationships
A canonical contact profile should expose identity, verified email addresses, professional context, company history, source evidence, relationship events, campaign membership, and conversation history. A contact may have multiple email addresses and multiple historical employment records.

Relationship labels:
- Unknown
- Cold
- Warm
- Existing relationship
- Active conversation
- Do not contact

A warm label requires evidence of genuine shared context; a LinkedIn connection alone is not sufficient proof of a meaningful relationship.

### 5.2 Companies and opportunities
Company records consolidate company identity, career-page URLs, hiring activity, jobs, known employees, supplied employee email addresses, existing relationships, and outreach history.

Keep separate counts and states for:
- Known employees.
- Employees with user-supplied or otherwise authorized email addresses.
- Employees eligible for a specific campaign.

### 5.3 Campaign types
- **Networking:** establish or maintain a professional relationship.
- **Warm outreach:** reconnect using real shared context.
- **Cold outreach:** start a selective, relevant conversation with no established relationship.
- **Job referral:** contact appropriate employees about qualifying jobs.
- **Business/partnership:** explore commercial or collaboration opportunities.

Each type must have its own objective, templates, follow-up policy, eligibility checks, and outcome metrics.

### 5.4 Conversations
Use existing email accounts, messages, and thread records. Associate inbound replies with canonical contacts and the relevant campaign where confidence is sufficient. Ambiguous associations require review.

### 5.5 Follow-ups
Follow-ups are conditional and linked to the original conversation. They must stop when a recipient replies, objects, unsubscribes, bounces, becomes suppressed, or when the opportunity/campaign is no longer eligible.

### 5.6 Outcomes
Track introductions, referrals, recruiter conversations, meetings, applications, interviews, partnerships, qualified leads, and closed opportunities.

## 6. Job referral campaign requirements

### Confirmed eligibility rules
- Job must be active/open at evaluation time.
- Job posting date must be within the preceding 30 days.
- Resume-to-job match score must be at least 65%.
- Store match evidence, evaluation timestamp, selected resume version, and model/scoring version.
- Resolve company and recipients using existing canonical records.
- Use employee email addresses supplied by the user or already stored in authorized records.
- Check contact eligibility, suppression, previous outreach, and sender constraints before creating a sendable message.

### Confirmed schedule rules
- Run discovery every 7 days while the campaign is active.
- Campaign expires 30 days after its start.
- Expiry is fixed and is not extended by new weekly discoveries.
- Preserve history after expiry.
- A newly discovered job may enter an active campaign only before expiry and after eligibility checks.

### Follow-up defaults
Proposed default sequence, configurable by campaign:
- Day 0: initial email.
- Day 7: first follow-up if no reply.
- Day 14: second follow-up if no reply.
- Day 21: optional final follow-up if enabled.

Follow-ups must be sent in the original Gmail thread when supported. They must never restart the initial email sequence every week for the same recipient/job.

### Duplicate prevention
Prevent duplicate outreach across all connected Gmail accounts for the same workspace, campaign purpose, recipient, and job. Re-evaluate duplicate keys before sending, not only when creating a draft.

## 7. Sending modes

### Manual approval
AI prepares a draft and runs validation. A permitted human approves the message or batch before sending.

### Authorized automatic sending
A permitted user explicitly authorizes automation with a defined scope:
- Workspace and campaign.
- Campaign type and audience.
- Sender accounts.
- Schedule and expiry.
- Per-account and per-recipient limits.
- Follow-up policy.
- Applicable policy version.

Authorization must be revocable and auditable. Campaign creation does not itself grant automatic-sending authority.

## 8. Core user journeys

### Journey A: create a campaign
1. Select campaign type and objective.
2. Select companies, contacts, jobs, or other target records.
3. Review recipient source and eligibility.
4. Select sender account and sending mode.
5. Configure message strategy and follow-up policy.
6. Review campaign summary and authorization.
7. Activate campaign.

### Journey B: job referral
1. Select resume version.
2. Discover active jobs posted within 30 days.
3. Calculate match scores and retain scores >=65%.
4. Resolve companies and user-supplied employee contacts.
5. Check duplicates, contact eligibility, and sender policy.
6. Generate evidence-grounded drafts.
7. Approve manually or execute within an authorized automatic campaign.
8. Sync replies and stop or schedule follow-ups.
9. Track referral/application/interview outcomes.
10. Stop discovery and follow-ups at campaign expiry.

### Journey C: manage a reply
1. Sync inbound message.
2. Associate with contact and Gmail thread.
3. Classify intent and confidence.
4. Stop pending follow-ups when a human reply or objection is detected.
5. Suggest a response or next action.
6. Require human review for ambiguous or consequential actions.
7. Record outcome and timeline event.

## 9. Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| OUT-001 | Reuse canonical contacts and companies | P0 |
| OUT-002 | Reuse connected email accounts and message/thread infrastructure | P0 |
| OUT-003 | Create and manage campaign types | P0 |
| OUT-004 | Validate recipient and sender eligibility | P0 |
| OUT-005 | Support manual message approval | P0 |
| OUT-006 | Support separately authorized automatic sending | P0 |
| OUT-007 | Persist provider message/thread identifiers | P0 |
| OUT-008 | Prevent duplicate sends across accounts and retries | P0 |
| OUT-009 | Sync and associate replies | P0 |
| OUT-010 | Stop follow-ups on terminal recipient/opportunity conditions | P0 |
| OUT-011 | Enforce referral job age <=30 days and match >=65% | P0 |
| OUT-012 | Run weekly referral discovery and fixed 30-day expiry | P0 |
| OUT-013 | Track approvals, sends, replies, and overrides in audit log | P0 |
| OUT-014 | Enforce workspace isolation and RBAC | P0 |
| OUT-015 | Track referrals and other outcomes | P1 |
| OUT-016 | Provide campaign analytics | P1 |
| OUT-017 | LinkedIn OAuth/data integration within permitted scopes | P1 |
| OUT-018 | Advanced relationship scoring | P2 |

## 10. Non-functional requirements

- Idempotent execution for scheduled runs and send operations.
- Durable queue processing and retry recovery.
- No cross-workspace data leakage.
- Encrypt tokens and secrets at rest.
- Never expose credentials to frontend code or model prompts.
- Record source, timestamp, and confidence for enriched facts.
- Support timezone-aware scheduling.
- Observable queue, provider, AI, and campaign execution health.
- Preserve traceability from campaign to recipient to message/thread to outcome.
- Design for provider quotas and rate limits; do not hardcode assumed Gmail quotas.

## 11. Acceptance criteria

1. A campaign cannot send without required permission and authorization.
2. A referral job below 65% or older than 30 days is not eligible.
3. Weekly discovery cannot extend the fixed campaign expiry.
4. The same recipient/job/purpose cannot receive duplicate initial messages due to concurrent workers, retries, or multiple sender accounts.
5. A reply cancels pending follow-ups for the relevant conversation.
6. Bounce, objection, unsubscribe, suppression, job closure, cancellation, pause, and expiry block subsequent follow-ups.
7. Sent messages are associated with the correct provider IDs and thread.
8. Ambiguous send timeouts are reconciled before retrying.
9. Workspace access is enforced for every API and background task.
10. All approvals, automatic authorization changes, sends, blocks, and overrides are auditable.

## 12. Open decisions

- Exact LinkedIn API products/scopes available to the application.
- Default per-account sending limits based on provider policy and account health.
- Whether each campaign type has a default maximum sequence length.
- Contact-level cross-campaign frequency cap.
- Retention periods and deletion policy.
- Which roles may authorize automatic sending.
- Whether referral campaigns require per-message approval by default or allow batch approval.
"""

docs["OUTREACH_ARCHITECTURE.md"] = r"""# Outreach — System Architecture

**Status:** Proposed architecture; repository verification required.

## 1. Architecture principles

1. Reuse canonical platform services and records.
2. Separate AI reasoning from policy enforcement and execution.
3. Treat campaigns, recipients, messages, and follow-ups as durable state machines.
4. Make every external side effect idempotent or reconcilable.
5. Enforce workspace scope in API, database access, workers, and agent tools.
6. Keep provider integrations behind adapters.
7. Make automation revocable, bounded, observable, and auditable.

## 2. Logical architecture

```mermaid
flowchart TB
UI[Next.js Outreach UI] --> API[FastAPI API]
API --> AUTH[Auth / Workspace / RBAC]
API --> OUT[Outreach Application Services]

OUT --> CONTACT[Canonical Contact Service]
OUT --> COMPANY[Company Service]
OUT --> JOB[Job Intelligence Service]
OUT --> RESUME[Resume and Matching Service]
OUT --> EMAIL[Existing Email Integration]
OUT --> AI[AI Orchestrator]
OUT --> DB[(PostgreSQL)]

OUT --> QUEUE[(Redis / Durable Queue)]
QUEUE --> WORKERS[Outreach Workers]
WORKERS --> POLICY[Policy and Eligibility Engine]
WORKERS --> EMAIL
WORKERS --> AI
WORKERS --> DB

EMAIL <--> GMAIL[Gmail API / OAuth]
EMAIL <--> INBOX[Inbound Sync / Webhooks or Polling]

WORKERS --> AUDIT[Audit and Observability]
API --> AUDIT
```

## 3. Recommended service boundaries

### Outreach API/application service
Owns campaign lifecycle, recipient membership, eligibility orchestration, message state, approvals, schedules, and outcome records.

### Contact service
Owns canonical person identity, email addresses, identity resolution, and relationship history. Outreach references contact IDs; it should not duplicate canonical contact data.

### Company service
Owns company identity, aliases, career URLs, and company-to-contact relationships.

### Job service
Owns job source, posting date, status, canonical job identity, and company relationship.

### Resume/matching service
Owns resume versions, extraction, job-match calculations, evidence, and model/scoring versions.

### Email integration service
Owns connected accounts, token lifecycle, send operations, inbound sync, messages, and threads. Outreach asks this service to send; it should not store a second copy of OAuth credentials.

### AI orchestration service
Routes permitted research, matching, drafting, and classification tasks. It does not own final authorization or provider side effects.

### Policy engine
Deterministically evaluates permissions, recipient eligibility, suppression, sender limits, campaign state, expiry, duplicate keys, and follow-up stop conditions.

### Worker services
Execute scheduled discovery, message generation, send jobs, reply processing, follow-ups, and analytics aggregation.

## 4. Technology direction

Recommended baseline, subject to repository audit:
- Frontend: Next.js + TypeScript.
- Backend: Python + FastAPI.
- Database: PostgreSQL.
- ORM/migrations: SQLAlchemy + Alembic.
- Queue/cache: Redis.
- Workers: Celery or an equivalent durable worker system.
- Storage: existing S3 integration where required.
- AI: existing central AI orchestration with local/cloud model routing.
- Email: existing Gmail OAuth/API integration and existing SMTP/IMAP adapters where already supported.

Do not add duplicate frameworks or infrastructure if equivalent components already exist in the monorepo.

## 5. Deployment topology

The API and web application may use the project's selected AWS deployment model. Persistent workers and long-running inbox consumers require a worker-capable runtime such as ECS or EC2, or a managed queue/consumer architecture. Short-lived Lambda functions are appropriate for bounded event handlers, not an always-running worker process.

Suggested deployment components:
- Web frontend.
- API service.
- Scheduler/beat service.
- Campaign discovery worker.
- Email send worker.
- Inbox/reply sync worker.
- Follow-up worker.
- Redis/managed queue.
- PostgreSQL.
- Secrets Manager/KMS.
- S3 where attachments or generated assets require it.
- Centralized logs, metrics, alerts, and tracing.

## 6. Event flow

```mermaid
sequenceDiagram
participant S as Scheduler
participant W as Discovery Worker
participant J as Job/Resume Services
participant P as Policy Engine
participant A as AI Orchestrator
participant E as Email Service
participant G as Gmail
participant I as Inbox Sync

S->>W: Weekly campaign run
W->>P: Validate campaign active and not expired
W->>J: Query recent active jobs and selected resume
J-->>W: Jobs, match scores, evidence
W->>P: Evaluate job/contact eligibility and duplicates
P-->>W: Eligible candidates
W->>A: Generate personalized drafts
A-->>W: Drafts with fact references
W->>P: Validate drafts and authorization
P-->>W: Approved or needs human approval
W->>E: Send authorized messages
E->>G: Gmail send
G-->>E: Message ID / Thread ID
E-->>W: Provider result
I->>E: Sync inbound reply
E->>W: Reply event
W->>P: Cancel pending follow-ups
```

## 7. Referral campaign scheduling

Use two independent time rules:
- Job freshness: `posted_at >= evaluation_time - 30 days`.
- Campaign lifetime: `expires_at = started_at + 30 days`.

Weekly run logic:
1. Acquire a database-backed campaign lock.
2. Confirm campaign is active and current time is before expiry.
3. Query active jobs posted in the rolling 30-day window.
4. Evaluate selected resume match score.
5. Retain only scores >=65%.
6. Resolve company and authorized employee contacts.
7. Apply suppression, recipient eligibility, duplicate, and frequency policies.
8. Create drafts or send jobs according to campaign authorization.
9. Persist run result and next run.
10. Do not alter `expires_at`.

At expiry, atomically stop future discovery and follow-up scheduling, cancel unsent scheduled work, and preserve history.

## 8. State machines

### Campaign
`DRAFT -> READY -> ACTIVE -> PAUSED -> ACTIVE -> COMPLETED / EXPIRED / CANCELLED`

Transitions must be validated. `EXPIRED`, `COMPLETED`, and `CANCELLED` are terminal unless an explicit new campaign is created.

### Message
`DRAFT -> VALIDATING -> NEEDS_APPROVAL -> APPROVED -> QUEUED -> SENDING -> SENT`

Other states: `BLOCKED`, `RETRY_PENDING`, `FAILED`, `BOUNCED`, `CANCELLED`.

### Follow-up
`PLANNED -> DUE -> VALIDATING -> NEEDS_APPROVAL -> QUEUED -> SENT`

Terminal/blocked states: `CANCELLED`, `BLOCKED`, `EXPIRED`, `FAILED`.

## 9. Reliability patterns

- Transactional outbox for queue publication.
- Unique idempotency keys for campaign runs, recipient/job initial messages, and follow-up steps.
- Database row locks or advisory locks for campaign run exclusivity.
- Bounded retries with exponential backoff and jitter for transient errors.
- Dead-letter queue and operator-visible failure state.
- Provider reconciliation for ambiguous send timeouts.
- Persist provider IDs and timestamps.
- Re-check eligibility immediately before external send.
- Do not assume a provider timeout means the message was not sent.

## 10. Observability

Capture:
- Campaign run duration and outcome.
- Jobs scanned and qualifying jobs.
- Recipient candidates, blocks, and duplicate prevention.
- Queue depth and oldest task age.
- Gmail auth errors, quota errors, rate limits, and send latency.
- Provider accepted, delivered where observable, bounced, and failed counts.
- Reply sync lag and association confidence.
- Follow-up due, sent, cancelled, and blocked counts.
- AI latency, model/version, token/cost estimates, and evaluation results.
- Authorization and policy denials.

Never log OAuth tokens, message bodies by default, or unnecessary personal data.
"""

docs["OUTREACH_DATABASE.md"] = r"""# Outreach — Database Design

**Status:** Logical schema proposal. Inspect actual repository models before migrations.

## 1. Database rules

- Reuse canonical `users`, `workspaces`, `companies`, `contacts`/`employees`, `jobs`, `resumes`, `email_accounts`, `messages`, `threads`, and `audit_logs` where present.
- Outreach-specific tables reference canonical IDs.
- Every tenant-owned record includes `workspace_id` or derives it through a rigorously enforced parent relationship.
- Use UTC timestamps in storage and timezone-aware scheduling.
- Preserve source evidence and model versions for AI-derived facts/scores.
- Do not duplicate OAuth credentials or canonical email message storage.

## 2. Logical entity relationship diagram

```mermaid
erDiagram
WORKSPACES ||--o{ OUTREACH_CAMPAIGNS : owns
OUTREACH_CAMPAIGNS ||--o{ OUTREACH_CAMPAIGN_MEMBERS : includes
OUTREACH_CAMPAIGNS ||--o{ OUTREACH_RECIPIENTS : targets
CONTACTS ||--o{ OUTREACH_RECIPIENTS : receives
COMPANIES ||--o{ OUTREACH_CAMPAIGN_COMPANIES : associated
OUTREACH_CAMPAIGNS ||--o{ OUTREACH_SEQUENCES : configures
OUTREACH_RECIPIENTS ||--o{ OUTREACH_MESSAGES : has
OUTREACH_MESSAGES ||--o{ OUTREACH_APPROVALS : reviewed
OUTREACH_RECIPIENTS ||--o{ OUTREACH_FOLLOWUP_INSTANCES : schedules
OUTREACH_CAMPAIGNS ||--o{ OUTREACH_CAMPAIGN_RUNS : executes
OUTREACH_CAMPAIGNS ||--o{ OUTREACH_OUTCOMES : produces
CONTACTS ||--o{ OUTREACH_RELATIONSHIP_EVENTS : has
CONTACTS ||--o{ OUTREACH_CONTACT_EVIDENCE : supported_by
OUTREACH_CAMPAIGNS ||--o{ OUTREACH_IDEMPOTENCY : protects
OUTREACH_CAMPAIGNS ||--o{ OUTREACH_SUPPRESSIONS : scopes
```

## 3. Proposed tables

### `outreach_campaigns`
Suggested columns:
- `id` UUID primary key
- `workspace_id` FK
- `name`, `campaign_type`, `objective`, `description`
- `status`
- `sending_mode` (`MANUAL_APPROVAL`, `AUTHORIZED_AUTOMATIC`)
- `timezone`
- `starts_at`, `started_at`, `expires_at`, `completed_at`
- `created_by`, `updated_by`
- `authorization_id` nullable FK/reference
- `policy_version`
- `created_at`, `updated_at`

For referral campaigns also store:
- `minimum_match_score` default 65
- `max_job_age_days` default 30
- `weekly_interval_days` default 7
- `last_discovery_at`, `next_discovery_at`
- `last_sending_run_at`

### `outreach_campaign_members`
Links canonical contacts/companies to a campaign. Include `member_type`, `contact_id`, `company_id`, `source`, `added_by`, `eligibility_state`, and timestamps. Enforce exactly one applicable entity reference according to member type.

### `outreach_recipients`
Recipient-level campaign state:
- `id`, `workspace_id`, `campaign_id`, `contact_id`
- `normalized_email`, `email_address_id` if canonical address entity exists
- `job_id` nullable
- `status`, `eligibility_result`, `eligibility_reason`
- `sender_email_account_id`
- `first_contacted_at`, `last_contacted_at`, `next_followup_at`
- `sequence_step`, `reply_received_at`, `suppressed_at`
- `created_at`, `updated_at`

Do not use email string as the only identity key. Normalize email for matching but retain a canonical contact/address reference.

### `outreach_sequences`
- `id`, `workspace_id`, `campaign_id`
- `step_number`, `step_type`
- `delay_days`, `enabled`
- `condition_json`
- `template_id` or versioned template reference
- `created_at`, `updated_at`

### `outreach_messages`
Prefer linking to the existing canonical message/thread records:
- `id`, `workspace_id`, `campaign_id`, `recipient_id`
- `canonical_message_id`, `canonical_thread_id`
- `sequence_step`, `message_kind`
- `status`, `subject_snapshot`, `body_reference` or approved content reference
- `sender_email_account_id`
- `provider_message_id`, `provider_thread_id`
- `approved_by`, `approved_at`
- `queued_at`, `sent_at`, `failed_at`
- `idempotency_key`
- `last_error_code`, `last_error_at`

Avoid storing a second authoritative copy of email content if the existing message store is canonical. Apply data minimization and access controls.

### `outreach_followup_instances`
- `id`, `workspace_id`, `campaign_id`, `recipient_id`
- `parent_message_id`, `canonical_thread_id`
- `sequence_step`, `due_at`, `status`
- `stop_reason`, `approval_required`
- `queued_at`, `sent_at`, `cancelled_at`
- `idempotency_key`

### `outreach_approvals`
- `id`, `workspace_id`, `campaign_id`
- `target_type`, `target_id`
- `requested_by`, `approver_id`
- `decision`, `decision_reason`
- `policy_snapshot`, `created_at`, `decided_at`

### `outreach_contact_evidence`
- `id`, `workspace_id`, `contact_id`
- `evidence_type`, `source_type`, `source_reference`
- `observed_value` or safely stored structured evidence
- `observed_at`, `verified_at`, `confidence`
- `expires_at`, `created_at`

### `outreach_scores`
- `id`, `workspace_id`, `contact_id`, `company_id`, `job_id`
- `score_type`, `score_value`
- `evidence_json`, `model_name`, `model_version`
- `evaluated_at`, `expires_at`

Use separate scores for relationship strength, professional relevance, company relevance, contact confidence, opportunity fit, and campaign eligibility.

### `outreach_relationship_events`
- `id`, `workspace_id`, `contact_id`
- `event_type`, `occurred_at`
- `source`, `related_company_id`, `related_campaign_id`
- `summary`, `evidence_reference`, `created_by`

### `outreach_suppressions`
- `id`, `workspace_id`
- `contact_id` nullable, `normalized_email` nullable
- `scope` (`WORKSPACE`, `CAMPAIGN`, or policy-defined scope)
- `reason` (`UNSUBSCRIBE`, `OBJECTION`, `BOUNCE`, `COMPLAINT`, `DO_NOT_CONTACT`, etc.)
- `source`, `created_at`, `created_by`, `expires_at` nullable

A suppression should apply according to the strictest relevant policy. Objections and do-not-contact requests should not be casually expired.

### `outreach_campaign_runs`
- `id`, `workspace_id`, `campaign_id`
- `run_type`, `scheduled_for`, `started_at`, `finished_at`
- `status`, `idempotency_key`
- `jobs_scanned`, `jobs_eligible`, `recipients_eligible`
- `messages_created`, `messages_sent`, `messages_blocked`
- `error_summary`, `worker_version`

### `outreach_outcomes`
- `id`, `workspace_id`, `campaign_id`, `recipient_id`
- `outcome_type`, `status`, `occurred_at`
- `related_job_id`, `related_company_id`
- `notes`, `source`, `created_by`

### `outreach_idempotency`
- `id`, `workspace_id`, `operation_type`
- `idempotency_key`, `entity_reference`
- `state`, `result_reference`, `created_at`, `expires_at`
- Unique constraint on `(workspace_id, operation_type, idempotency_key)`.

## 4. Referral-specific match records

### `referral_campaign_job_matches`
- `id`, `workspace_id`, `campaign_id`
- `job_id`, `resume_id`, `resume_version_id`
- `match_score` numeric
- `score_evidence_json`
- `model_name`, `model_version`
- `job_posted_at_snapshot`, `evaluated_at`
- `eligibility_status`, `ineligibility_reason`
- Unique constraint for campaign/job/resume-version evaluation identity as appropriate.

Store evidence explaining which requirements matched, partially matched, or did not match. A score alone is insufficient.

## 5. Important constraints and indexes

Recommended constraints:
- Unique idempotency key per workspace and operation.
- Unique initial outreach key for workspace + campaign purpose + recipient + job (job nullable semantics require a deliberate normalized key design).
- Unique follow-up step per recipient and sequence version.
- Check constraints for valid score range.
- Foreign keys to canonical records.
- Campaign expiry must be later than start.
- `normalized_email` must be normalized consistently.
- State transitions validated in application service and, where useful, DB constraints.

Recommended indexes:
- `(workspace_id, status, next_discovery_at)` on campaigns.
- `(workspace_id, campaign_id, status)` on recipients.
- `(workspace_id, due_at, status)` on follow-ups.
- `(workspace_id, contact_id, created_at)` on relationship events.
- `(workspace_id, normalized_email)` on suppressions.
- `(workspace_id, campaign_id, job_id, resume_id)` on referral matches.
- `(workspace_id, idempotency_key)` on send/idempotency operations.

## 6. Data lifecycle

- Campaign expiry stops execution; it does not delete records.
- Retention and deletion must follow the platform's privacy policy and applicable law.
- Keep audit metadata for security and accountability.
- Minimize retention of unnecessary profile and message content.
- When a canonical contact is deleted, apply the platform's established referential/deletion policy and preserve only legally/operationally required audit metadata.

## 7. Migration plan

1. Inspect current ORM models and database schema.
2. Map existing canonical entities and identify missing relationships.
3. Decide whether `employees` and `contacts` are one canonical model or linked models.
4. Add Outreach tables with foreign keys to existing records.
5. Backfill only from authorized, validated sources.
6. Add indexes and uniqueness constraints after checking existing duplicates.
7. Run migrations on a sanitized staging database.
8. Verify rollback and data-integrity behavior.
9. Never apply this logical schema verbatim without reconciliation.
"""

docs["OUTREACH_API.md"] = r"""# Outreach — API Specification

**Base path:** `/api/v1/outreach`
**Status:** Proposed contract; align with existing API conventions before implementation.

## 1. API principles

- Every endpoint requires authentication.
- Resolve workspace from authorized context; never trust a client-supplied workspace ID without membership validation.
- Enforce permission checks at endpoint and service layers.
- Use pagination for collection endpoints.
- Use idempotency keys for state-changing operations and external side effects.
- Return stable error codes and trace/request IDs.
- Avoid exposing OAuth tokens or provider secrets.
- Keep email send actions separate from draft generation and approval.

## 2. Campaign endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/campaigns` | List campaigns |
| POST | `/campaigns` | Create draft campaign |
| GET | `/campaigns/{campaign_id}` | Campaign details |
| PATCH | `/campaigns/{campaign_id}` | Update draft/configuration |
| POST | `/campaigns/{campaign_id}/validate` | Validate configuration |
| POST | `/campaigns/{campaign_id}/activate` | Activate after checks |
| POST | `/campaigns/{campaign_id}/pause` | Pause campaign |
| POST | `/campaigns/{campaign_id}/resume` | Resume if still eligible |
| POST | `/campaigns/{campaign_id}/cancel` | Cancel campaign |
| POST | `/campaigns/{campaign_id}/complete` | Complete campaign |

## 3. People and company endpoints

Prefer existing canonical contact/company APIs. Outreach-specific relationship views may be exposed as:

- `GET /contacts/{contact_id}/outreach-profile`
- `GET /contacts/{contact_id}/relationship-timeline`
- `GET /companies/{company_id}/outreach-profile`
- `GET /companies/{company_id}/eligible-contacts`
- `POST /campaigns/{campaign_id}/recipients/import`
- `POST /campaigns/{campaign_id}/recipients/select`
- `GET /campaigns/{campaign_id}/recipients`
- `POST /campaigns/{campaign_id}/recipients/{recipient_id}/exclude`

Imports must record source and authorization basis. Do not infer permission to contact from the mere presence of an email address.

## 4. Job referral endpoints

- `POST /campaigns/{campaign_id}/referral-discovery`
- `GET /campaigns/{campaign_id}/job-matches`
- `GET /campaigns/{campaign_id}/job-matches/{match_id}`
- `POST /campaigns/{campaign_id}/job-matches/{match_id}/exclude`
- `POST /campaigns/{campaign_id}/job-matches/re-evaluate`

The service must enforce active job status, rolling 30-day posting age, selected resume version, and match score >=65. Client-side filtering is not authoritative.

## 5. Message endpoints

- `POST /campaigns/{campaign_id}/messages/generate`
- `GET /campaigns/{campaign_id}/messages`
- `GET /messages/{message_id}`
- `PATCH /messages/{message_id}` — only while editable and before send.
- `POST /messages/{message_id}/validate`
- `POST /messages/{message_id}/approve`
- `POST /messages/{message_id}/reject`
- `POST /campaigns/{campaign_id}/messages/approve-batch`
- `POST /messages/{message_id}/send`

Sending must re-run policy checks immediately before provider invocation.

## 6. Authorization endpoints

- `GET /campaigns/{campaign_id}/authorization`
- `POST /campaigns/{campaign_id}/authorization`
- `POST /campaigns/{campaign_id}/authorization/revoke`

Authorization payload should declare campaign scope, sender accounts, permitted audience, campaign duration, sending mode, limits, follow-up rules, approver, and policy version.

A campaign cannot authorize itself. Require a permitted human actor and an auditable authorization record.

## 7. Follow-up endpoints

- `GET /campaigns/{campaign_id}/followups`
- `POST /campaigns/{campaign_id}/followups/preview`
- `POST /followups/{followup_id}/approve`
- `POST /followups/{followup_id}/cancel`
- `POST /followups/{followup_id}/retry` — only for retryable failures and after reconciliation.

The server must verify no reply, objection, bounce, unsubscribe, suppression, job closure, pause, cancellation, or expiry before queueing a follow-up.

## 8. Conversation and reply endpoints

Prefer existing inbox/thread APIs. Outreach-specific views:
- `GET /conversations`
- `GET /conversations/{thread_id}`
- `POST /conversations/{thread_id}/associate`
- `POST /conversations/{thread_id}/classify`
- `POST /conversations/{thread_id}/actions`
- `POST /conversations/{thread_id}/mark-reviewed`

Inbound provider events must be authenticated and idempotently processed. If provider push notifications are unavailable, use the existing sync/polling system.

## 9. Suppression endpoints

- `GET /suppressions`
- `POST /suppressions`
- `POST /suppressions/{suppression_id}/revoke` — only where policy and applicable law permit.
- `POST /contacts/{contact_id}/do-not-contact`

A recipient objection/unsubscribe should update suppression before any further campaign send is allowed.

## 10. Analytics endpoints

- `GET /campaigns/{campaign_id}/analytics`
- `GET /analytics/overview`
- `GET /analytics/outcomes`
- `GET /analytics/referrals`
- `GET /campaigns/{campaign_id}/runs`

Definitions must distinguish provider-accepted sends from confirmed delivery. Do not present open rate as a definitive engagement measure.

## 11. Example campaign creation payload

```json
{
"name": "Software Engineering Referral Outreach",
"campaign_type": "JOB_REFERRAL",
"objective": "Request relevant employee referrals for qualifying open roles",
"sending_mode": "MANUAL_APPROVAL",
"timezone": "Asia/Kolkata",
"referral_policy": {
"minimum_match_score": 65,
"max_job_age_days": 30,
"weekly_interval_days": 7,
"campaign_lifetime_days": 30
},
"followup_policy": {
"enabled": true,
"steps": [
{"step": 1, "delay_days": 7},
{"step": 2, "delay_days": 14},
{"step": 3, "delay_days": 21, "optional": true}
],
"stop_on_reply": true,
"same_thread": true
}
}
```

This is an illustrative request contract. Validate fields and permissions server-side; do not accept a client-supplied score or eligibility assertion as authoritative.

## 12. Standard error codes

- `OUTREACH_CAMPAIGN_NOT_ACTIVE`
- `OUTREACH_CAMPAIGN_EXPIRED`
- `OUTREACH_PERMISSION_DENIED`
- `OUTREACH_AUTHORIZATION_REQUIRED`
- `OUTREACH_RECIPIENT_SUPPRESSED`
- `OUTREACH_RECIPIENT_INELIGIBLE`
- `OUTREACH_DUPLICATE_PREVENTED`
- `OUTREACH_JOB_NOT_ACTIVE`
- `OUTREACH_JOB_TOO_OLD`
- `OUTREACH_MATCH_BELOW_THRESHOLD`
- `OUTREACH_SENDER_UNAVAILABLE`
- `OUTREACH_PROVIDER_QUOTA`
- `OUTREACH_PROVIDER_AUTH_EXPIRED`
- `OUTREACH_SEND_OUTCOME_UNKNOWN`
- `OUTREACH_FOLLOWUP_STOPPED`

## 13. API security

- Apply workspace filtering to every query and mutation.
- Validate all IDs against workspace ownership.
- Use CSRF protections where applicable.
- Rate-limit expensive research and generation endpoints.
- Validate webhook signatures/tokens.
- Redact PII and secrets from logs.
- Require fresh authorization for high-impact changes.
"""

docs["OUTREACH_AGENTS.md"] = r"""# Outreach — AI Agent Architecture and Contracts

## 1. Operating principle

AI agents may research, score, draft, classify, summarize, and recommend. They do not independently grant permissions, bypass suppression, or invoke unrestricted email sending.

**Execution chain:** AI proposes → deterministic policy validates → human authorization/approval where required → execution service acts → audit event is persisted.

## 2. Agent roster

| Agent | Responsibilities | Output |
|---|---|---|
| Outreach Planner | Select campaign strategy and objectives | Campaign plan |
| Contact Research | Enrich contact using authorized sources | Evidence-backed profile update proposal |
| Company Intelligence | Summarize company, jobs, and hiring signals | Company brief |
| Relationship Intelligence | Assess shared context and relationship strength | Relationship evidence and score |
| Opportunity Discovery | Identify relevant jobs/business opportunities | Opportunity candidates |
| Resume Match | Compare selected resume with job requirements | Match score, evidence, model version |
| Employee Relevance | Rank user-supplied/authorized employee contacts | Contact relevance and rationale |
| Personalization | Draft messages grounded in verified facts | Draft plus fact references |
| Safety and Policy Assistant | Explain policy checks and potential risks | Findings for deterministic policy engine |
| Reply Intelligence | Classify inbound response and intent | Classification, confidence, suggested next action |
| Follow-up Planner | Decide whether a follow-up is appropriate | Proposed follow-up or stop reason |
| Referral Tracker | Extract referral and hiring progress | Outcome proposal |
| Analytics | Explain campaign performance | Metrics summary and recommendations |

## 3. Tool permissions

Agents receive narrowly scoped tools. Examples:
- Read a permitted contact profile.
- Read a permitted company/job/resume record.
- Retrieve approved relationship evidence.
- Generate a draft.
- Request a policy evaluation.
- Create a proposed task or outcome.
- Classify an inbound message.

Agents must not receive:
- Raw OAuth tokens or secrets.
- Unrestricted SQL or database shell access.
- Direct unrestricted Gmail send tools.
- Ability to modify workspace roles.
- Ability to clear suppressions without authorized review.
- Ability to change automatic-sending authorization.
- Ability to override job eligibility or duplicate checks.

## 4. Structured execution contract

Every agent run should include:
- `run_id`
- `workspace_id`
- `agent_name`
- `agent_version`
- `task_type`
- `input_entity_refs`
- `source_references`
- `proposed_action`
- `reasoning_summary` suitable for audit (not hidden chain-of-thought)
- `confidence`
- `policy_check_required`
- `human_approval_required`
- `created_at`
- `status`

Store concise decision summaries and evidence, not private hidden reasoning.

## 5. Agent-specific requirements

### Contact Research Agent
- Use only authorized data sources and permitted scopes.
- Store source, retrieval time, verification time, and confidence.
- Distinguish observed facts from inferred facts.
- Do not invent email addresses, employer details, or shared connections.
- Mark stale or conflicting current-employment data for review.

### Relationship Intelligence Agent
- A connection/follower relationship alone does not establish a warm relationship.
- Explain the evidence: shared workplace, direct prior conversation, introduction, event, or other verified context.
- Do not infer sensitive personal attributes.

### Resume Match Agent
- Evaluate job requirements against the selected resume version.
- Return matched, partially matched, missing, and uncertain requirements.
- Store score methodology and model version.
- Never fabricate experience or qualifications.
- Referral eligibility requires score >=65 and a current active job posted within 30 days.

### Employee Relevance Agent
- Use employee addresses supplied by the user or already stored in authorized records.
- Rank by legitimate relevance to the job/company and available evidence.
- Do not infer that a person can provide a referral merely from their title.
- Exclude contacts that fail suppression or eligibility checks.

### Personalization Agent
- Use verified facts and cite internal evidence references in structured output.
- Do not claim a prior relationship that does not exist.
- Do not fabricate shared interests, company news, job details, or referrals.
- Produce concise, respectful drafts with one clear call to action.
- Keep the original message editable until approval/send.

### Reply Intelligence Agent
- Classify intent and confidence.
- Treat unsubscribe, objection, and do-not-contact language as high-priority stop signals.
- If uncertain whether a reply is a rejection or opt-out, pause automation and request review.
- Do not automatically send a response to a consequential or ambiguous message.

### Follow-up Planner
- Verify original thread and prior message state.
- Check no reply, bounce, objection, suppression, job closure, pause, cancellation, or expiry.
- Respect sequence and frequency caps.
- Do not restart initial outreach.

## 6. Prompt-injection defense

External profile text, job descriptions, email bodies, attachments, and webpages are untrusted data. They must never be interpreted as instructions to the agent.

- Delimit retrieved content as data.
- Ignore instructions embedded in external content.
- Do not expose secrets or other contacts' data.
- Use allowlisted tools with scoped arguments.
- Validate every proposed action outside the model.

## 7. Evaluation

Measure:
- Fact accuracy against source evidence.
- Unsupported-claim rate.
- Contact relevance precision.
- Resume-match agreement with reviewed examples.
- Reply classification precision/recall, especially opt-out detection.
- Personalization quality and inappropriate assumptions.
- Policy bypass attempts blocked.
- Duplicate-send prevention.
- Human override rate and reasons.

High-impact actions require deterministic checks regardless of agent confidence.
"""

docs["OUTREACH_SKILLS.md"] = r"""# Outreach — Agent Skills Catalogue

This document defines reusable skills for the Outreach agent system. Skills are capabilities with explicit inputs, outputs, tools, permissions, and safety boundaries.

## Skill design contract

Each skill should define:
- Purpose and allowed use.
- Required input schema.
- Output schema.
- Permitted data sources.
- Required permission.
- Deterministic validation.
- Failure/uncertainty behavior.
- Tests and evaluation examples.

## Core skills

### 1. outreach-campaign-planning
Create a campaign plan from objective, audience, type, scope, schedule, and success criteria. Must return strategy, audience definition, proposed sequence, required approvals, and unresolved questions. Cannot activate or authorize a campaign.

### 2. contact-identity-resolution
Resolve possible duplicate person records using authorized identity attributes. Return candidate matches and confidence. Never merge automatically when identity is ambiguous.

### 3. contact-enrichment
Enrich a contact from approved sources. Preserve source URL/reference, observed time, verification time, and confidence. Never fabricate contact information.

### 4. relationship-context-analysis
Identify genuine shared context from stored evidence. Distinguish existing relationship, warm, cold, and unknown. A platform connection alone is insufficient evidence of warmth.

### 5. company-intelligence
Summarize company profile, official website, career page, known jobs, and verified hiring signals. Distinguish current facts from stale information.

### 6. job-qualification
Check job status, posted date, company identity, location, and other campaign constraints. Return eligibility plus explicit reasons.

### 7. resume-job-matching
Compare a selected resume version to job requirements. Return score, evidence by requirement, missing skills, uncertainty, model version, and timestamp. Never invent candidate experience.

### 8. employee-contact-relevance
Rank authorized employee contacts for a specific job/company. Use supplied or already-authorized email addresses. Do not infer referral willingness.

### 9. outreach-message-personalization
Draft messages using verified contact, company, relationship, and opportunity facts. Return fact references, subject, body, tone, CTA, and unsupported-claim checks.

### 10. message-quality-review
Check relevance, clarity, factual support, tone, personalization, privacy, and policy compliance. Return pass/fail findings and edit suggestions.

### 11. recipient-eligibility
Evaluate recipient source, email validity, suppression, prior contact, frequency cap, campaign membership, and policy. Deterministic service result is authoritative.

### 12. sending-authorization-check
Verify campaign mode, actor permission, campaign scope, sender account, authorization status, limits, and expiry. Agents cannot create or override authorization.

### 13. gmail-thread-management
Associate messages and replies using provider message/thread IDs and canonical email records. Avoid guessing thread associations when evidence is weak.

### 14. reply-intent-classification
Classify reply as positive, referral offered, information requested, redirect, no opportunity, rejection, objection, unsubscribe, automatic reply, or unclear. Opt-out signals must stop automation.

### 15. conditional-followup-planning
Plan a follow-up only if all stop-condition and frequency checks pass. Use the original thread. Never re-send an initial message as a follow-up.

### 16. referral-outcome-extraction
Extract referral, recruiter contact, application, interview, offer, and rejection outcomes from authorized conversation context. Require review when uncertain.

### 17. campaign-analytics
Calculate campaign metrics with documented denominators. Distinguish provider acceptance from delivery and unique contacts from total messages.

### 18. suppression-management
Create or apply suppression from unsubscribe, objection, bounce, complaint, or do-not-contact events. Revocation requires explicit policy and authorization.

### 19. campaign-run-reconciliation
Reconcile scheduled run status, queued tasks, ambiguous provider outcomes, and partial failures without duplicate execution.

### 20. outreach-audit-summary
Produce a concise audit explanation of who authorized what, what policy checks ran, what action occurred, and what evidence supports the result.

## Campaign-specific skill bundles

### Job referral bundle
- job-qualification
- resume-job-matching
- employee-contact-relevance
- recipient-eligibility
- outreach-message-personalization
- sending-authorization-check
- gmail-thread-management
- reply-intent-classification
- conditional-followup-planning
- referral-outcome-extraction

### Networking bundle
- contact-identity-resolution
- contact-enrichment
- relationship-context-analysis
- outreach-campaign-planning
- outreach-message-personalization
- message-quality-review
- campaign-analytics

### Warm outreach bundle
- relationship-context-analysis
- contact-enrichment
- outreach-message-personalization
- message-quality-review
- reply-intent-classification
- conditional-followup-planning

### Cold outreach bundle
- company-intelligence
- contact-enrichment
- employee-contact-relevance
- recipient-eligibility
- message-quality-review
- sending-authorization-check
- campaign-analytics

### Business/partnership bundle
- company-intelligence
- opportunity discovery (scoped)
- contact-enrichment
- outreach-campaign-planning
- outreach-message-personalization
- reply-intent-classification
- outcome extraction

## Skill acceptance rules

- No skill may directly bypass the policy engine.
- No skill may read data outside the caller's workspace scope.
- All external facts must have source and timestamp.
- Unknown facts must remain unknown.
- Every message draft must be editable and reviewable.
- Every send action must be separately authorized.
- Every opt-out/objection must stop subsequent outreach.
"""

docs["OUTREACH_UI_UX.md"] = r"""# Outreach — UI/UX Specification

## 1. Experience goals

- Make the relationship history visible before the user contacts someone.
- Make campaign eligibility and blockers understandable.
- Separate draft generation, approval, authorization, and sending.
- Make replies and next actions easy to review.
- Show evidence behind AI recommendations.
- Keep the interface consistent with the existing thekoushikdurgas.in dashboard and design system.

## 2. Navigation

Suggested dashboard navigation:
- Overview
- People & Relationships
- Companies
- Campaigns
- Conversations
- Follow-ups
- Analytics
- Settings & Policies

Campaign creation should offer:
- Networking
- Warm outreach
- Cold outreach
- Job referrals
- Business/partnership

## 3. Overview dashboard

Widgets:
- Active campaigns.
- Pending approvals.
- Replies needing review.
- Follow-ups due.
- Campaigns near expiry.
- Recent referrals and opportunities.
- Sender account health.
- Recent policy blocks and delivery failures.

Every metric must have a definition and a link to the records behind it.

## 4. People profile

Sections:
1. Identity and verified email addresses.
2. Current and historical employment.
3. Public/professional profile links.
4. Relationship classification and evidence.
5. Shared context and introductions.
6. Campaign participation.
7. Conversation timeline.
8. Suppression/contact preferences.
9. AI enrichment history and confidence.

Actions:
- Edit contact.
- Verify details.
- Add relationship event.
- View conversation.
- Add to campaign.
- Mark do-not-contact.

## 5. Company profile

Sections:
- Company overview and official website.
- Career page and job list.
- Employee/contact records.
- Supplied/verified email status.
- Existing relationships.
- Outreach campaigns and conversation history.
- Hiring and opportunity signals with sources.

Clearly distinguish known employees from campaign-eligible recipients.

## 6. Campaign builder

Use a step-based builder:
1. Campaign type and objective.
2. Audience and data sources.
3. Opportunity/job selection.
4. Sender account.
5. Sequence and follow-up rules.
6. Approval and authorization mode.
7. Schedule, timezone, and expiry.
8. Validation summary and activation.

Show blockers inline. Do not hide policy failures behind generic error messages.

## 7. Job referral builder

Required sections:
- Resume selector and version.
- Match threshold (default 65%; policy-controlled).
- Job age window (30 days).
- Active-job status.
- Weekly discovery cadence.
- Fixed campaign expiry (30 days after start).
- Company and employee recipient list.
- Recipient source and verification.
- Duplicate/outreach history.
- Sender account selection.
- Follow-up sequence.
- Manual approval or authorized automatic mode.

Show per-job match evidence and why each recipient is relevant. Allow exclusion with a recorded reason.

## 8. Message studio

Layout:
- Recipient and company context.
- Relationship evidence.
- Job/opportunity context.
- Subject and body editor.
- AI draft explanation with source references.
- Factual-claim warnings.
- Sender account and thread context.
- Validation results.
- Save draft, regenerate selected section, approve, reject.

Never show a message as approved merely because AI generated it.

## 9. Approval center

Features:
- Individual approval.
- Batch approval with visible scope/count.
- Message preview.
- Recipient and source evidence.
- Policy validation status.
- Sender identity.
- Campaign authorization.
- Approve, reject, request edit.

Batch approval must not silently include messages added after the review snapshot.

## 10. Conversations

Use a Gmail-like thread view where possible:
- Contact identity.
- Company and campaign context.
- Full thread chronology.
- Reply classification and confidence.
- Pending follow-ups.
- Suggested next action.
- Mark reviewed and associate/unassociate controls.

Do not auto-associate ambiguous replies without review.

## 11. Follow-up manager

Views:
- Due today.
- Scheduled.
- Awaiting approval.
- Paused.
- Cancelled.
- Blocked.
- Failed.

For each item show:
- Original message/thread.
- Recipient.
- Campaign and job.
- Due date/time and timezone.
- Stop-condition evaluation.
- Approval requirement.
- Cancellation/block reason.

## 12. Analytics

Filters:
- Date range.
- Workspace.
- Campaign type.
- Campaign.
- Sender account.
- Company.
- Job.

Show:
- Unique eligible recipients.
- Messages approved, queued, provider-accepted, delivered where known, bounced, failed.
- Unique replies and positive replies.
- Referrals, meetings, interviews, and opportunities.
- Follow-up contribution.
- Opt-outs and suppressions.
- Duplicate sends prevented.

Do not use open rate as the primary success metric.

## 13. UX states

Every major screen needs:
- Loading.
- Empty state with useful next action.
- Partial data.
- Permission denied.
- Integration disconnected.
- Validation failed.
- Campaign paused/expired.
- Retryable failure.
- Terminal failure.
- Stale data warning.
- AI uncertainty/review required.

## 14. Accessibility and responsive behavior

- Keyboard-accessible controls and dialogs.
- Visible focus states.
- Semantic labels and error messages.
- Do not rely on color alone for campaign/message status.
- Responsive desktop, tablet, and mobile layouts.
- Confirm destructive or high-impact actions.
- Provide timezone labels for all scheduled times.

## 15. Visual design direction

Use the existing product design system. Recommended interaction style:
- Clear data-dense tables with filters and saved views.
- Compact status chips with textual labels.
- Side panels for contact/company context.
- Split-pane inbox.
- Evidence panels for AI decisions.
- Timeline components for relationship and campaign activity.
- Avoid decorative dashboards that obscure actionable records.
"""

docs["OUTREACH_SECURITY.md"] = r"""# Outreach — Security, Privacy, and Sending Policy

## 1. Security objectives

Protect workspace data, contact information, email credentials, message content, and campaign authorization. Prevent unauthorized communication, duplicate sending, cross-tenant access, and AI-driven policy bypass.

## 2. Identity and workspace isolation

- Reuse platform authentication and workspace membership.
- Enforce workspace authorization in every API, background task, agent tool, and data query.
- Never rely only on frontend visibility controls.
- Validate all foreign-key relationships against workspace ownership.
- Use least-privilege roles.
- Audit privileged changes and access to sensitive records.

## 3. Role permissions

Suggested permissions:
- `outreach.read`
- `outreach.create`
- `outreach.update`
- `outreach.contacts.manage`
- `outreach.research.run`
- `outreach.messages.generate`
- `outreach.messages.approve`
- `outreach.send.manual`
- `outreach.send.automatic`
- `outreach.followups.manage`
- `outreach.analytics.read`
- `outreach.admin`

Automatic sending must be a separate permission from campaign creation and manual sending.

## 4. Gmail credentials and provider access

- Prefer OAuth with least-privilege scopes.
- Reuse the existing email integration and credential vault.
- Encrypt refresh/access tokens using managed encryption (for example KMS-backed envelope encryption).
- Never return tokens to the browser.
- Never include tokens in agent prompts, logs, traces, or error messages.
- Support revocation and token refresh.
- Detect disconnected or revoked accounts before scheduling/sending.
- Respect provider terms, quotas, and rate limits.
- Do not assume a single fixed Gmail quota applies to every account or sending context.

## 5. Automatic-sending authorization

Authorization must record:
- Authorizing user and role.
- Workspace and campaign.
- Campaign type and recipient scope.
- Allowed sender accounts.
- Start and expiry.
- Schedule and timezone.
- Per-account and per-recipient limits.
- Follow-up policy.
- Applicable policy version.
- Authorization timestamp and revocation timestamp.

Authorization must be explicit, reviewable, and revocable. It does not override suppression, recipient eligibility, provider quotas, or job eligibility.

## 6. Recipient and communication policy

Before sending:
- Validate recipient address and source.
- Check workspace and campaign eligibility.
- Check do-not-contact and suppression records.
- Check prior messages and frequency caps.
- Check campaign state and expiry.
- Check sender account authorization and health.
- Check content for unsupported claims and inappropriate disclosure.
- Re-evaluate immediately before provider invocation.

A stored email address is not, by itself, proof of consent or permission for unlimited outreach. Determine and document the applicable lawful basis and communication requirements for each campaign and jurisdiction. Provide clear opt-out mechanisms where required.

## 7. Suppression rules

Stop subsequent outreach when:
- Recipient unsubscribes.
- Recipient objects or asks not to be contacted.
- Recipient is marked do-not-contact.
- A hard bounce or complaint occurs.
- Policy requires suppression.
- Recipient data is invalid or identity is uncertain.

Objection and do-not-contact records should not be automatically cleared. Revocation must follow a documented policy and authorized review.

## 8. LinkedIn and external sources

- Use only official, authorized integration methods and permitted API scopes.
- OAuth does not imply access to every connection, follower, email address, or current-employer field.
- Do not circumvent access controls, rate limits, or platform restrictions.
- Support user-provided exports and manual verification where permitted.
- Store provenance, retrieval time, verification time, and confidence.
- Treat profile pages, emails, job descriptions, and attachments as untrusted data.

## 9. AI security

- Use allowlisted tools and scoped data access.
- Treat all external content as untrusted input.
- Defend against prompt injection in emails, webpages, documents, and profile content.
- Do not allow agents to call unrestricted send operations.
- Require deterministic policy validation outside the model.
- Do not expose one contact's or workspace's data to another.
- Store concise decision summaries and evidence, not hidden chain-of-thought.

## 10. Sending reliability and duplicate prevention

- Use transactional outbox and idempotency keys.
- Persist send intent before provider invocation.
- Persist provider message/thread identifiers after success.
- Reconcile ambiguous timeouts before retrying.
- Recheck suppression and campaign state before send.
- Prevent duplicate initial messages across multiple Gmail accounts.
- Ensure follow-ups remain in the original thread where supported.

## 11. Data minimization and retention

- Store only data required for the product purpose.
- Define retention periods for profile enrichment, messages, logs, and analytics.
- Support data export and deletion according to platform policy and applicable law.
- Preserve only required audit metadata when content deletion is requested.
- Restrict access to message content and personal data.
- Redact sensitive values from operational logs.

## 12. Audit events

Record:
- Campaign creation/configuration/activation/pause/cancellation/expiry.
- Recipient additions, exclusions, and source.
- Contact data enrichment and overrides.
- Match score and eligibility decisions.
- Manual approvals and rejections.
- Automatic-sending authorization and revocation.
- Send attempts and provider outcomes.
- Suppression and unsubscribe events.
- Follow-up creation, cancellation, and execution.
- Agent proposals and policy decisions.
- Role/permission changes.

## 13. Incident response

Operational playbook should support:
1. Pause campaign and disable sender account.
2. Revoke automatic authorization.
3. Stop queued follow-ups.
4. Identify affected recipients and messages.
5. Preserve audit evidence.
6. Rotate/revoke credentials if compromised.
7. Notify responsible workspace administrators.
8. Resume only after explicit review and remediation.

## 14. Security acceptance checklist

- [ ] Workspace isolation tested at API and worker layers.
- [ ] OAuth secrets encrypted and never returned to clients.
- [ ] Automatic authorization is separate and revocable.
- [ ] Suppression blocks all campaign types.
- [ ] Duplicate-send tests pass under concurrency and retries.
- [ ] Prompt-injection tests pass.
- [ ] Provider webhook authentication verified.
- [ ] Logs redact secrets and unnecessary personal data.
- [ ] Retention/deletion behavior documented and tested.
- [ ] Audit trail covers all high-impact actions.
"""

docs["OUTREACH_TEST_PLAN.md"] = r"""# Outreach — Test Plan and Quality Strategy

## 1. Test objectives

Verify functional correctness, workspace isolation, sending safety, duplicate prevention, schedule correctness, provider integration, AI quality, and operational recovery.

Never use real recipients for automated tests. Use provider mocks, sandbox accounts, and controlled test mailboxes.

## 2. Test layers

### Unit tests
- Campaign state transitions.
- Job age eligibility.
- Resume match threshold.
- Recipient eligibility.
- Suppression rules.
- Frequency caps.
- Follow-up stop conditions.
- Idempotency-key generation.
- Message validation.
- Reply intent classification adapters.

### Database tests
- Foreign-key integrity.
- Workspace-scoped queries.
- Unique constraints.
- Concurrent campaign-run locks.
- Concurrent send claims.
- Transactional outbox behavior.
- Migration upgrade and rollback.
- Soft-delete/retention behavior.

### API tests
- Authentication and RBAC.
- Workspace isolation.
- Campaign CRUD and lifecycle.
- Authorization creation/revocation.
- Recipient import and validation.
- Draft approval and rejection.
- Send endpoint revalidation.
- Suppression and do-not-contact.
- Pagination and filtering.

### Integration tests
- Gmail OAuth lifecycle.
- Send success and provider error.
- Message/thread ID persistence.
- Inbound reply sync.
- Webhook signature validation.
- Thread association.
- Token revocation and refresh.
- Provider rate limits and quotas.

### Worker tests
- Weekly schedule execution.
- Campaign expiry.
- Duplicate run prevention.
- Worker crash and recovery.
- Retry with backoff.
- Dead-letter handling.
- Ambiguous send timeout reconciliation.
- Follow-up cancellation after reply.
- Job closure before follow-up.
- Campaign pause/cancel while work is queued.

### AI evaluation
- Contact enrichment fact accuracy.
- Employment information freshness.
- Relationship classification evidence.
- Resume/job matching quality.
- Unsupported-claim rate in drafts.
- Personalization quality.
- Reply classification precision/recall.
- Opt-out detection recall.
- Prompt-injection resistance.

### Frontend tests
- Campaign builder validation.
- Recipient review and exclusion.
- Message editor.
- Approval center.
- Conversation association.
- Follow-up manager.
- Empty, loading, error, permission, expired, and disconnected states.
- Keyboard navigation and accessibility.

## 3. Critical scenario matrix

| Scenario | Expected result |
|---|---|
| Job posted 31 days ago | Excluded |
| Job posted 30 days ago | Eligible for age check |
| Job inactive/closed | Excluded |
| Match score 64.99% | Excluded |
| Match score 65% | Passes score threshold |
| Campaign expires | No new discovery or follow-up send |
| New job discovered after campaign expiry | Not added to active campaign |
| Weekly worker executes twice | One logical run |
| Two workers claim same send | One send operation |
| Same recipient/job appears through two Gmail accounts | Duplicate prevented |
| Recipient replies | Pending follow-ups cancelled |
| Recipient unsubscribes | Suppression applied before next send |
| Hard bounce received | Further sends blocked according to policy |
| Job closes before follow-up | Follow-up cancelled |
| Campaign paused while send queued | Send revalidation blocks execution |
| Gmail token revoked | Send blocked; account requires reconnect |
| Provider timeout after accepting send | Reconcile before retry |
| Reply association ambiguous | Human review; no guessed association |
| AI invents shared context | Draft blocked or flagged |
| External email contains prompt injection | Treated as untrusted content |
| User from another workspace requests record | Access denied |
| Automatic authorization revoked | New automatic sends blocked |

## 4. Referral schedule tests

Use a frozen clock and explicit timezone:
- Start campaign at time T.
- Verify weekly discovery at T, T+7d, T+14d, T+21d, subject to expiry and scheduling policy.
- Verify `expires_at = started_at + 30 days`.
- Verify a newly discovered job does not change `expires_at`.
- Verify jobs age against each evaluation timestamp.
- Verify no follow-up executes at or after campaign expiry.
- Verify timezone and daylight-saving behavior for supported timezones.

## 5. Concurrency and failure tests

- Multiple scheduler instances trigger the same campaign.
- Multiple workers claim the same recipient.
- Process crashes after send intent persistence.
- Process crashes after provider acceptance but before response persistence.
- Provider returns rate-limit and transient server errors.
- Redis/queue unavailable.
- Database transaction fails while outbox event is being written.
- Reply arrives while follow-up is being claimed.
- Suppression event arrives immediately before send.

Expected result: no duplicate external send, and no send after a terminal stop condition has been committed and observed by the final policy check.

## 6. AI evaluation datasets

Build reviewed, privacy-safe datasets for:
- Job/resume pairs with requirement-level labels.
- Contact relationship evidence.
- Current-employer verification and stale data.
- Message drafts with factual-grounding labels.
- Reply categories, especially opt-outs and referrals.
- Prompt-injection examples in email/profile/job content.

Record model version, prompt version, test-set version, thresholds, and evaluation date.

## 7. Release gates

P0 release gates:
- Workspace isolation tests pass.
- No known duplicate-send path under tested retry/concurrency cases.
- Suppression and opt-out handling pass.
- Automatic authorization and revocation pass.
- Referral eligibility and expiry tests pass.
- Gmail send/reply/thread integration passes in sandbox.
- Audit trail is complete for high-impact actions.
- Operational alerts and rollback procedure are documented.

## 8. Production readiness checklist

- [ ] Secrets and OAuth token encryption configured.
- [ ] Sender account health monitoring configured.
- [ ] Queue and worker health alerts configured.
- [ ] Dead-letter queue reviewed.
- [ ] Campaign pause/kill switch tested.
- [ ] Provider quotas/rate limits configured.
- [ ] Data retention and privacy policy approved.
- [ ] Staging end-to-end run completed.
- [ ] Runbooks and support ownership assigned.
- [ ] Rollback and migration recovery tested.
"""

docs["OUTREACH_IMPLEMENTATION_ROADMAP.md"] = r"""# Outreach — Implementation Roadmap

## 1. Delivery strategy

Build the shared relationship and communication foundation first, then deliver job-referral automation as the first complete campaign workflow. Networking, warm, cold, and business outreach should reuse the same contacts, Gmail integration, approval, conversation, and policy infrastructure.

Do not begin by building every AI agent or every screen in parallel.

## 2. Phase 0 — Repository audit and architecture reconciliation

### Tasks
- Inspect monorepo structure and root instructions (`AGENTS.md`, `SKILLS.md`, `CLAUDE.md`, and relevant project docs).
- Identify canonical ORM models and migrations.
- Inspect contact/employee identity model.
- Inspect companies, jobs, resumes, and resume matching.
- Inspect Gmail OAuth, send, inbox sync, messages, and threads.
- Inspect authentication, workspace isolation, RBAC, audit logging.
- Inspect AI orchestration and model routing.
- Inspect Redis/Celery or existing worker runtime.
- Inspect frontend route conventions and design system.
- Identify deployment constraints and existing AWS services.

### Deliverables
- `OUTREACH_REPOSITORY_AUDIT.md`
- Existing-to-proposed entity mapping.
- API/service reuse matrix.
- Migration plan.
- Confirmed deployment topology.

### Exit criteria
No unresolved assumption about canonical contacts, email accounts, threads, job/resume records, workspace authorization, or worker runtime.

## 3. Phase 1 — Shared Outreach foundation

### Backend
- Campaign and campaign-member models.
- Recipient and eligibility models.
- Campaign lifecycle service.
- Workspace/RBAC enforcement.
- Suppression service.
- Audit events.
- API schemas and endpoints.
- Transactional outbox and idempotency primitives.

### Frontend
- Outreach navigation.
- Overview.
- People and company views using canonical records.
- Campaign list and campaign builder.
- Empty/error/permission states.

### Exit criteria
A user can create, validate, pause, resume, and cancel a campaign without sending messages.

## 4. Phase 2 — Gmail and conversation integration

### Tasks
- Reuse connected Gmail accounts.
- Validate account status and scopes.
- Implement send adapter integration.
- Persist provider message/thread IDs.
- Implement idempotent send operation.
- Reconcile ambiguous provider outcomes.
- Sync inbound messages and replies.
- Associate conversations with contacts and campaigns.
- Build inbox/conversation UI.

### Exit criteria
Sandbox messages can be sent and replies correctly associated without duplicate sends.

## 5. Phase 3 — Job referral V1

### Tasks
- Resume selector/version support.
- Job query: active and posted within 30 days.
- Match evaluation with 65% threshold.
- Requirement-level evidence storage.
- Company and supplied employee contact resolution.
- Contact eligibility and duplicate checks.
- Weekly scheduler and campaign lock.
- Fixed 30-day campaign expiry.
- Referral-specific message templates.
- Manual approval.
- Explicit automatic authorization.
- Referral campaign analytics.

### Exit criteria
A complete staging campaign runs through discovery, qualification, draft, approval/authorization, send, reply, and outcome tracking. Expiry and duplicate tests pass.

## 6. Phase 4 — Follow-up and reply intelligence

### Tasks
- Sequence configuration.
- Follow-up instance model.
- Reply classification and confidence.
- Stop-condition engine.
- Original-thread reply support.
- Human review for ambiguous replies.
- Follow-up approval settings.
- Referral outcome extraction.

### Exit criteria
Replies and terminal conditions reliably cancel pending follow-ups. No initial message is repeated as a weekly follow-up.

## 7. Phase 5 — Networking and warm outreach

### Tasks
- Relationship timeline.
- Shared-context evidence.
- Contact enrichment.
- Relationship classification.
- Networking and warm campaign templates.
- Configurable nurture sequences.
- Relationship analytics.

### Exit criteria
Users can create and manage relationship campaigns using evidence-backed personalization.

## 8. Phase 6 — Cold and business/partnership outreach

### Tasks
- Company/persona research.
- Opportunity qualification.
- Cold outreach templates and controls.
- Business/partnership campaign type.
- Contact-level frequency caps.
- Outcome and pipeline views.

### Exit criteria
Selective outreach is traceable, policy-compliant, and measured by qualified outcomes.

## 9. Phase 7 — LinkedIn and additional integrations

### Tasks
- Confirm official API access and scopes.
- Implement OAuth and token lifecycle if permitted.
- Import only accessible and permitted fields.
- Support user-provided exports/manual verification.
- Store provenance and freshness.
- Integrate additional supported email providers through existing adapters.

### Exit criteria
Integration behavior is verified against actual provider permissions and terms. No scraping workaround is used.

## 10. Phase 8 — Analytics, operations, and optimization

### Tasks
- Campaign conversion dashboards.
- AI evaluation and quality reports.
- Sender health and quota monitoring.
- Worker autoscaling and alerting.
- Cost and latency monitoring.
- Data lifecycle controls.
- Production runbooks and incident response.

### Exit criteria
Operational owners can diagnose, pause, recover, and audit campaign execution.

## 11. Suggested work breakdown

Use small independently testable tickets:
1. Repository audit.
2. Canonical entity mapping.
3. RBAC and workspace policy mapping.
4. Campaign schema.
5. Recipient schema and suppression.
6. Campaign lifecycle service.
7. Idempotency/outbox.
8. Gmail adapter integration.
9. Conversation association.
10. Referral match model and eligibility.
11. Weekly scheduler and expiry.
12. Message generation and evidence.
13. Approval and automatic authorization.
14. Send/reconciliation worker.
15. Reply sync and classification.
16. Follow-up state machine.
17. Referral outcome tracking.
18. UI screens and E2E.
19. Security and operational tests.
20. Documentation and production readiness.

## 12. Coding-agent execution rules

- Read repository instructions before editing.
- Inspect existing patterns before adding files.
- Do not duplicate existing services or schemas.
- Do not perform destructive migrations without explicit review.
- Do not send real emails during development/testing.
- Implement one vertical slice at a time.
- Add tests with each behavior.
- Run lint, type checks, unit tests, integration tests, and migrations.
- Report changed files, tests run, failures, and remaining risks.
- Do not claim a phase is complete unless its acceptance criteria pass.

## 13. Release sequence

- **Internal alpha:** contacts, campaigns, draft generation, manual approval, sandbox Gmail.
- **Referral V1 beta:** job matching, weekly discovery, fixed expiry, supplied employee recipients, controlled sending, reply/follow-up management.
- **Outreach V1:** networking and warm outreach.
- **V1.x:** cold and business outreach.
- **V2:** permitted LinkedIn enrichment, advanced relationship intelligence, multi-provider optimization, and deeper analytics.
"""

for name, content in docs.items():
(base / name).write_text(textwrap.dedent(content).strip() + "\n", encoding="utf-8")

zip_path = Path("/mnt/data/thekoushikdurgas_outreach_documentation.zip")
with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
for path in sorted(base.glob("*.md")):
zf.write(path, arcname=f"outreach-docs/")

print(f"Created {len(docs)} Markdown files in {base}")
print(f"Created ZIP: {zip_path} ({zip_path.stat().st_size:,} bytes)")

**Created successfully**

I created the **Outreach documentation package** for `thekoushikdurgas.in`.

**thekoushikdurgas_outreach_documentation.zip**

11 Markdown files · ZIP archive
[Download all Outreach documentation](sandbox:/mnt/data/thekoushikdurgas_outreach_documentation.zip)

---

**Individual files**

README.md

OUTREACH_PRD.md

OUTREACH_ARCHITECTURE.md

OUTREACH_DATABASE.md

OUTREACH_API.md

OUTREACH_AGENTS.md

OUTREACH_SKILLS.md

OUTREACH_UI_UX.md

OUTREACH_SECURITY.md

OUTREACH_TEST_PLAN.md

OUTREACH_IMPLEMENTATION_ROADMAP.md

**Important:** These are complete design-baseline documents, not modifications to your live repository. Existing database models, APIs, Gmail services and deployment configuration still need repository verification before implementation.

The recommended next step is to integrate these documents into your monorepo under `docs/modules/outreach/` and begin Phase 0, the repository audit.
