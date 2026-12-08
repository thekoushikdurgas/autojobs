# Outreach — System Architecture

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
