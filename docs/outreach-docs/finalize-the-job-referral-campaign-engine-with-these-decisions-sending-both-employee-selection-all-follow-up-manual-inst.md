The Job Referral Campaign Engine is now specified as a core module of **thekoushikdurgas.in**, not a separate application or database.

I am carrying forward the existing architecture:

- Frontend: Next.js + TypeScript.
- Backend: Python + FastAPI modular monolith.
- Database: PostgreSQL + Alembic.
- Background processing: Redis + Celery.
- File storage: AWS S3.
- AI: Hybrid local/cloud model routing.
- API: REST + GraphQL where appropriate.
- Infrastructure: Docker, AWS and GitHub Actions.
- Monorepo: pnpm/Turborepo for frontend and `uv` for Python.

The module will reuse your existing company, employee, job, resume, email account, workspace and authentication records. It will not create duplicate versions of these systems.

# Job Referral Campaign Engine — Implementation Specification

**Product configuration**
**Decisions finalized**

| Configuration | Final decision |
|---|---|
| Sending mode | Both manual approval and authorized automatic sending |
| Employee selection | All employee emails supplied by the user |
| Follow-up | Manually configured per campaign |
| Gmail | Existing connected accounts |
| Companies | Existing company database |
| Employees | Existing employee database |
| Vacancies | Existing job database |
| Resume | Existing resume database |
| Workspace | Existing personal/business workspace |
| AI operation | Hybrid AI + human approval |

---

**Module identifier:** `referral_campaigns`

**Main objective:** Turn company and employee data into personalized, trackable job referral campaigns.

## 1. Product scope and functional requirements

The module has ten functional domains.

| Domain | Required functionality |
|---|---|
| Campaign management | Create, edit, pause, resume and archive campaigns |
| Company selection | Select existing companies |
| Employee selection | Import or select all supplied employee emails |
| Job matching | Associate campaigns with existing vacancies |
| Resume intelligence | Match resume experience against selected jobs |
| AI personalization | Generate individual emails |
| Gmail integration | Send from connected Gmail accounts |
| Follow-up management | User-configured reminders and sequences |
| Reply intelligence | Detect and classify incoming responses |
| Referral tracking | Track referral confirmation and outcomes |

### Campaign lifecycle

```text
DRAFT
↓
CONFIGURATION
↓
RECIPIENT_VALIDATION
↓
JOB_AND_RESUME_MATCHING
↓
EMAIL_GENERATION
↓
REVIEW
↓
APPROVED
↓
SCHEDULED / READY
↓
SENDING
↓
SENT
↓
REPLY_DETECTED
↓
REFERRAL_IN_PROGRESS
↓
REFERRED / COMPLETED
```

Additional terminal and exception states:

- PAUSED
- CANCELLED
- FAILED
- PARTIALLY_SENT
- CLOSED
- ARCHIVED

Campaign status and individual message status must be separate. One failed message must not mark an entire campaign as failed.

## 2. Repository implementation structure

Add the following modules to your existing monorepo.

```text
thekoushikdurgas/
│
├── apps/
│ ├── web/
│ │ └── src/
│ │ ├── app/
│ │ │ └── (dashboard)/
│ │ │ └── referral-campaigns/
│ │ │ ├── page.tsx
│ │ │ ├── create/
│ │ │ ├── [campaignId]/
│ │ │ ├── recipients/
│ │ │ ├── review/
│ │ │ ├── analytics/
│ │ │ └── settings/
│ │ ├── components/
│ │ │ └── referral-campaigns/
│ │ ├── hooks/
│ │ └── lib/
│ │
│ ├── api/
│ │ └── app/
│ │ └── modules/
│ │ └── referral_campaigns/
│ │ ├── router.py
│ │ ├── dependencies.py
│ │ ├── models/
│ │ ├── schemas/
│ │ ├── repositories/
│ │ ├── services/
│ │ ├── policies/
│ │ ├── events/
│ │ ├── tasks/
│ │ └── tests/
│ │
│ └── workers/
│ └── referral_campaigns/
│ ├── campaign_worker.py
│ ├── recipient_worker.py
│ ├── email_worker.py
│ ├── reply_worker.py
│ └── analytics_worker.py
│
├── packages/
│ ├── api-client/
│ ├── shared-types/
│ ├── validation/
│ └── ui/
│
├── database/
│ └── migrations/
│
├── agents/
│ └── referral-campaigns/
│ ├── campaign-planner.md
│ ├── recipient-manager.md
│ ├── job-matching.md
│ ├── email-personalizer.md
│ ├── sending-controller.md
│ ├── reply-intelligence.md
│ └── referral-tracker.md
│
├── skills/
│ └── referral-campaigns/
│ ├── campaign-planning/
│ │ └── SKILL.md
│ ├── recipient-validation/
│ │ └── SKILL.md
│ ├── resume-job-matching/
│ │ └── SKILL.md
│ ├── email-personalization/
│ │ └── SKILL.md
│ ├── campaign-sending/
│ │ └── SKILL.md
│ ├── reply-classification/
│ │ └── SKILL.md
│ └── referral-tracking/
│ └── SKILL.md
│
├── docs/
│ └── modules/
│ └── referral-campaigns/
│ ├── README.md
│ ├── ARCHITECTURE.md
│ ├── DATABASE.md
│ ├── API.md
│ ├── AGENTS.md
│ ├── SKILLS.md
│ ├── UI_UX.md
│ ├── SECURITY.md
│ ├── TESTING.md
│ └── DEPLOYMENT.md
│
└── tests/
└── referral_campaigns/
```

The existing shared authentication, workspace, email, company and job modules remain the owners of their respective data.

## 3. Database architecture and migrations

### 3.1 Database ownership

The following entities must be reused:

| Existing entity | Referral module usage |
|---|---|
| Users | Campaign creator and approver |
| Workspaces | Campaign ownership and isolation |
| Companies | Selected target companies |
| Employees / Contacts | Target referral recipients |
| Jobs | Selected vacancies |
| Resumes | User's selected resume |
| Email Accounts | Existing Gmail connection |
| Email Messages | Sent and received message references |
| Email Threads | Conversation tracking |
| Planner Tasks | Follow-up and interview tasks |
| AI Runs | Agent execution history |
| Audit Logs | Approval and sending history |

Before writing migrations, inspect the existing SQLAlchemy models and identify the actual table names, primary keys, tenant keys and deletion policies. Do not assume that the illustrative foreign keys below match your existing schema.

### 3.2 New tables

Create these tables using Alembic.

| Table | Purpose |
|---|---|
| `referral_campaigns` | Main campaign configuration |
| `referral_campaign_companies` | Company associations |
| `referral_campaign_jobs` | Selected vacancies |
| `referral_campaign_recipients` | Individual target employees |
| `referral_campaign_messages` | Personalized email messages |
| `referral_campaign_sequences` | User-configured follow-up steps |
| `referral_campaign_approvals` | Approval records |
| `referral_campaign_events` | Campaign activity history |
| `referral_campaign_suppressions` | Contact-level suppression |
| `referral_campaign_referrals` | Confirmed referral outcomes |
| `referral_campaign_ai_runs` | AI execution metadata |
| `referral_campaign_idempotency` | Duplicate operation prevention |

### 3.3 Core SQL migration

The following is the proposed PostgreSQL schema. Existing table references must be mapped to your canonical models before running the migration.

```
-- Migration: referral_campaigns_001
-- All tenant-owned records must include workspace_id.

CREATE TABLE referral_campaigns (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
created_by UUID NOT NULL,

name VARCHAR(200) NOT NULL,
description TEXT,

status VARCHAR(32) NOT NULL DEFAULT 'draft',
sending_mode VARCHAR(32) NOT NULL DEFAULT 'manual_approval',

selection_mode VARCHAR(32) NOT NULL DEFAULT 'all',
followup_mode VARCHAR(32) NOT NULL DEFAULT 'manual',

sending_account_id UUID,
resume_id UUID,

timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Kolkata',

requires_approval BOOLEAN NOT NULL DEFAULT TRUE,
auto_send_authorized BOOLEAN NOT NULL DEFAULT FALSE,

created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

CHECK (sending_mode IN (
'manual_approval', 'authorized_auto', 'both'
)),
CHECK (selection_mode = 'all'),
CHECK (followup_mode = 'manual')
);

CREATE INDEX idx_referral_campaigns_workspace
ON referral_campaigns(workspace_id, created_at DESC);

CREATE TABLE referral_campaign_companies (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
campaign_id UUID NOT NULL
REFERENCES referral_campaigns(id) ON DELETE CASCADE,
company_id UUID NOT NULL,
created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
UNIQUE(campaign_id, company_id)
);

CREATE TABLE referral_campaign_jobs (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
campaign_id UUID NOT NULL
REFERENCES referral_campaigns(id) ON DELETE CASCADE,
job_id UUID NOT NULL,
matching_status VARCHAR(32) NOT NULL DEFAULT 'pending',
created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
UNIQUE(campaign_id, job_id)
);

CREATE TABLE referral_campaign_recipients (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
campaign_id UUID NOT NULL
REFERENCES referral_campaigns(id) ON DELETE CASCADE,

employee_id UUID,
contact_id UUID,
company_id UUID NOT NULL,

email VARCHAR(320) NOT NULL,
normalized_email VARCHAR(320) NOT NULL,

source VARCHAR(32) NOT NULL,
validation_status VARCHAR(32) NOT NULL DEFAULT 'pending',
relevance_status VARCHAR(32) NOT NULL DEFAULT 'pending',

recipient_status VARCHAR(32) NOT NULL DEFAULT 'pending',

suppression_checked_at TIMESTAMPTZ,
created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

UNIQUE(campaign_id, normalized_email)
);

CREATE INDEX idx_referral_recipients_company
ON referral_campaign_recipients(company_id);

CREATE INDEX idx_referral_recipients_status
ON referral_campaign_recipients(campaign_id, recipient_status);

CREATE TABLE referral_campaign_messages (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
campaign_id UUID NOT NULL
REFERENCES referral_campaigns(id) ON DELETE CASCADE,
recipient_id UUID NOT NULL
REFERENCES referral_campaign_recipients(id),

job_id UUID,
email_account_id UUID,

message_type VARCHAR(32) NOT NULL DEFAULT 'initial',
subject TEXT NOT NULL,
body_html TEXT,
body_text TEXT NOT NULL,

status VARCHAR(32) NOT NULL DEFAULT 'draft',

provider_message_id TEXT,
provider_thread_id TEXT,

approved_by UUID,
approved_at TIMESTAMPTZ,

sent_at TIMESTAMPTZ,
failure_reason TEXT,

created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_referral_messages_recipient
ON referral_campaign_messages(recipient_id, created_at DESC);

CREATE TABLE referral_campaign_sequences (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
campaign_id UUID NOT NULL
REFERENCES referral_campaigns(id) ON DELETE CASCADE,

step_number INTEGER NOT NULL,
delay_days INTEGER NOT NULL,
template_id UUID,
requires_manual_confirmation BOOLEAN NOT NULL DEFAULT TRUE,

created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

UNIQUE(campaign_id, step_number),
CHECK(step_number > 0),
CHECK(delay_days >= 0)
);

CREATE TABLE referral_campaign_approvals (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
campaign_id UUID NOT NULL
REFERENCES referral_campaigns(id) ON DELETE CASCADE,

message_id UUID,
approver_id UUID NOT NULL,

approval_type VARCHAR(32) NOT NULL,
decision VARCHAR(32) NOT NULL,

approved_payload_hash VARCHAR(128),
decided_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE referral_campaign_events (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
campaign_id UUID NOT NULL
REFERENCES referral_campaigns(id) ON DELETE CASCADE,

recipient_id UUID,
message_id UUID,

event_type VARCHAR(64) NOT NULL,
event_data JSONB NOT NULL DEFAULT '{}',

occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_referral_events_campaign
ON referral_campaign_events(campaign_id, occurred_at DESC);

CREATE TABLE referral_campaign_suppressions (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
normalized_email VARCHAR(320) NOT NULL,
company_id UUID,

reason VARCHAR(64) NOT NULL,
source VARCHAR(32) NOT NULL,
created_by UUID,

created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

UNIQUE(workspace_id, normalized_email)
);

CREATE TABLE referral_campaign_referrals (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
campaign_id UUID NOT NULL
REFERENCES referral_campaigns(id),
recipient_id UUID NOT NULL
REFERENCES referral_campaign_recipients(id),

job_id UUID,
referral_status VARCHAR(32) NOT NULL DEFAULT 'offered',

referral_reference TEXT,
notes TEXT,

confirmed_at TIMESTAMPTZ,
created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE referral_campaign_ai_runs (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
campaign_id UUID NOT NULL
REFERENCES referral_campaigns(id),

recipient_id UUID,
agent_name VARCHAR(100) NOT NULL,
model_name VARCHAR(120),

input_hash VARCHAR(128),
output JSONB NOT NULL DEFAULT '{}',
confidence NUMERIC(5,4),

status VARCHAR(32) NOT NULL,
created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE referral_campaign_idempotency (
id UUID PRIMARY KEY,
workspace_id UUID NOT NULL,
campaign_id UUID NOT NULL,
idempotency_key VARCHAR(200) NOT NULL,
operation VARCHAR(64) NOT NULL,
result JSONB,
created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

UNIQUE(workspace_id, idempotency_key)
);
```

### 3.4 Migration rules

Implement migrations in separate, reversible stages:

1. `001_create_referral_campaigns`
2. `002_create_recipients_and_company_links`
3. `003_create_messages_and_approvals`
4. `004_create_followups_and_events`
5. `005_create_suppressions_and_referral_records`
6. `006_add_indexes_and_constraints`
7. `007_add_permissions_and_audit_events`

Additional requirements:

- Add actual foreign keys after mapping existing model IDs.
- Use `ON DELETE RESTRICT` for referenced companies, jobs, employees and resumes where historical campaign integrity matters.
- Keep historical campaign records when an employee or job is archived.
- Encrypt or tokenize sensitive data.
- Do not duplicate email bodies if the existing email service already owns their storage; use canonical message references.
- Apply workspace-scoped uniqueness and query filtering.
- Use transactional migrations and test rollback.
- Use an outbox pattern for sending and event publication.

## 4. API specification

Base route:

`/api/v1/referral-campaigns`

All endpoints require authentication, workspace authorization, permission checks and audit logging.

### Campaign APIs

| Method | Endpoint | Function |
|---|---|---|
| POST | `/` | Create campaign |
| GET | `/` | List campaigns |
| GET | `/{id}` | Campaign details |
| PATCH | `/{id}` | Update campaign |
| POST | `/{id}/pause` | Pause |
| POST | `/{id}/resume` | Resume |
| POST | `/{id}/cancel` | Cancel |
| POST | `/{id}/archive` | Archive |

### Company, employee and job APIs

| Method | Endpoint | Function |
|---|---|---|
| POST | `/{id}/companies` | Add companies |
| GET | `/{id}/companies` | List companies |
| POST | `/{id}/recipients/import` | Import employee emails |
| GET | `/{id}/recipients` | List all recipients |
| POST | `/{id}/recipients/validate` | Validate addresses |
| POST | `/{id}/recipients/select-all` | Include all supplied recipients |
| POST | `/{id}/jobs` | Attach jobs |
| GET | `/{id}/jobs` | View attached vacancies |
| POST | `/{id}/match` | Run job/resume matching |

### Email generation and sending APIs

| Method | Endpoint | Function |
|---|---|---|
| POST | `/{id}/generate` | Generate email drafts |
| GET | `/{id}/messages` | List drafts and messages |
| GET | `/messages/{messageId}` | Message details |
| PATCH | `/messages/{messageId}` | Edit message |
| POST | `/messages/{messageId}/approve` | Approve individual message |
| POST | `/{id}/approve-batch` | Approve selected messages |
| POST | `/{id}/send` | Start sending |
| POST | `/{id}/schedule` | Schedule authorized campaign |
| POST | `/{id}/retry-failed` | Retry eligible failures |

### Follow-up and reply APIs

| Method | Endpoint | Function |
|---|---|---|
| POST | `/{id}/followups` | Create manual follow-up plan |
| GET | `/{id}/followups` | List reminders |
| POST | `/followups/{id}/prepare` | Prepare next follow-up draft |
| POST | `/followups/{id}/approve` | Approve follow-up |
| POST | `/followups/{id}/cancel` | Cancel reminder |
| POST | `/webhooks/email-events` | Process provider events |
| GET | `/{id}/replies` | List detected replies |
| POST | `/replies/{id}/classify` | Re-run classification |
| POST | `/replies/{id}/associate` | Associate response |

### Referral and analytics APIs

| Method | Endpoint | Function |
|---|---|---|
| POST | `/{id}/referrals` | Record referral |
| PATCH | `/referrals/{id}` | Update referral |
| GET | `/{id}/analytics` | Campaign metrics |
| GET | `/{id}/activity` | Full activity timeline |
| GET | `/{id}/export` | Export campaign records |

### Example campaign creation request

```
{
"name": "Software Engineer Referral Campaign",
"sending_mode": "both",
"selection_mode": "all",
"followup_mode": "manual",
"company_ids": [
"existing-company-uuid"
],
"job_ids": [
"existing-job-uuid"
],
"resume_id": "existing-resume-uuid",
"email_account_id": "existing-gmail-account-uuid",
"recipient_selection": {
"include_all_supplied_employees": true,
"exclude_suppressed": true,
"deduplicate": true
},
"followup_settings": {
"manual_configuration_required": true,
"automatic_sending": false
}
}
```

The API must verify that every referenced ID belongs to the authorized workspace or is explicitly shared with it.

### Example email generation request

```
{
"campaign_id": "campaign-uuid",
"generation_options": {
"tone": "professional",
"goal": "job_referral",
"personalize_per_recipient": true,
"include_job_information": true,
"include_resume_information": true,
"avoid_unverified_claims": true
}
}
```

### Example send request

```
{
"campaign_id": "campaign-uuid",
"mode": "manual_approval",
"recipient_ids": [
"recipient-uuid-1",
"recipient-uuid-2"
],
"idempotency_key": "campaign-send-batch-001",
"confirmation": {
"sender_account_verified": true,
"recipient_list_reviewed": true,
"message_content_reviewed": true
}
}
```

For automatic mode, require a separately recorded campaign authorization with a defined recipient scope, approved content policy, account and sending limits. Never interpret the existence of an automatic mode as blanket permission to send every future message.

## 5. Sending engine and campaign execution

This is a critical subsystem because sending must be reliable, recoverable and auditable.

### 5.1 Sending modes

**Mode A — Manual approval**
**Human-controlled**
1. AI generates drafts.
2. User reviews recipients and content.
3. User approves messages.
4. Worker sends approved messages.
5. Delivery and reply events are monitored.

---

**Mode B — Authorized automatic sending**
**Policy-controlled**
1. User explicitly enables automatic sending for a campaign.
2. User defines recipient scope and approved content rules.
3. AI generates messages within those rules.
4. Safety agent validates every recipient and message.
5. Worker sends eligible messages.
6. Exceptions are routed for manual review.

---

**Mode C — Both**
The campaign can use manual approval for some messages and authorized automatic sending for others. Each message records its actual execution mode.

### 5.2 Sending state machine

```text
DRAFT
↓
VALIDATING
↓
READY
↓
APPROVED
↓
QUEUED
↓
SENDING
├── SENT
├── RETRY_PENDING
├── FAILED
└── BLOCKED
```

Message-level rules:

- One unique sending operation per message.
- One recipient per personalized referral message by default.
- Never expose employee addresses through CC or BCC to other recipients.
- Use the selected connected Gmail account.
- Check Gmail account quota and provider restrictions.
- Persist the sending request before invoking the provider.
- Persist provider Message-ID and Thread ID after success.
- Reconcile ambiguous timeouts before retrying.
- Never retry a message when the provider may already have accepted it without first checking for duplicate delivery.
- Keep delivery status distinct from SMTP/API acceptance.

### 5.3 Sending queue

Recommended Celery tasks:

```python
validate_campaign
import_campaign_recipients
resolve_company_contacts
match_campaign_jobs
match_resume_to_jobs
generate_recipient_email
validate_message_policy
approve_campaign_batch
enqueue_campaign_messages
send_referral_email
reconcile_gmail_sent_message
process_email_reply
prepare_manual_followup
update_campaign_analytics
```

Use separate queues:

| Queue | Priority |
|---|---|
| `referral_validation` | Normal |
| `referral_ai_generation` | Normal |
| `referral_sending` | High |
| `referral_replies` | High |
| `referral_followups` | Normal |
| `referral_analytics` | Low |

Workers must support retries, dead-letter handling, cancellation and graceful shutdown.

## 6. AI agent architecture

Integrate the following agents into your existing central orchestrator.

**Referral Campaign Orchestrator**
Owns campaign planning, execution policy, task delegation and result reconciliation.

---

**Campaign Planner**
Build campaign configuration from company and job selections.

**Recipient Manager**
Resolve every supplied employee address and detect duplicates.

**Job Matching Agent**
Connect selected jobs and employee relevance.

**Resume Matching Agent**
Analyze existing resume against vacancies.

**Email Personalization Agent**
Generate individual referral requests.

**Campaign Safety Agent**
Enforce permissions, suppression and sending policies.

**Sending Controller**
Execute approved or explicitly authorized sends.

**Reply Intelligence Agent**
Identify incoming replies and their intent.

**Follow-up Agent**
Prepare user-configured reminders and drafts.

**Referral Tracker**
Track referral confirmations and outcomes.

### 6.1 Agent execution policies

| Agent | Read access | Write access |
|---|---|---|
| Campaign Planner | Companies, jobs, resumes | Draft campaign |
| Recipient Manager | Employees, contacts, domains | Recipient staging |
| Job Matching | Jobs, companies | Job associations |
| Resume Matching | Resumes, jobs | Match results |
| Personalization | Jobs, resumes, contacts | Email drafts |
| Safety Agent | All campaign policies | Allow/block decisions |
| Sending Controller | Approved messages, Gmail accounts | Send operations |
| Reply Intelligence | Email messages and threads | Reply classifications |
| Follow-up Agent | Threads, campaign settings | Draft reminders/tasks |
| Referral Tracker | Replies, jobs, contacts | Referral status |

Agents must never have unrestricted direct database access or bypass the API's authorization and domain policies.

### 6.2 Agent skills

Create these reusable skills under `skills/referral-campaigns/`.

| Skill | Input | Output |
|---|---|---|
| `campaign-planning` | Company and job IDs | Campaign plan |
| `recipient-validation` | Employee email list | Validated recipient records |
| `resume-job-matching` | Resume and job | Match score and evidence |
| `employee-relevance` | Employee and job | Relevance assessment |
| `email-personalization` | Recipient, job and resume | Individual draft |
| `campaign-sending` | Approved message | Provider execution result |
| `reply-classification` | Email thread | Reply category |
| `manual-followups` | Campaign configuration | Follow-up drafts and tasks |
| `referral-tracking` | Conversation and referral data | Referral state |
| `campaign-analytics` | Campaign events | Performance report |

Each `SKILL.md` should contain:

1. Skill name and description.
2. Activation conditions.
3. Required inputs.
4. Optional inputs.
5. Execution steps.
6. Tool permissions.
7. Output schema.
8. Failure handling.
9. Safety restrictions.
10. Test cases and evaluation criteria.

### 6.3 Example skill specification

```
---
name: email-personalization
description: Generate individualized job referral emails
---

# Objective

Generate a truthful, relevant and professional referral
request for an existing employee contact.

# Inputs

- company_id
- employee_id or contact_id
- recipient_email
- job_id
- resume_id
- campaign_id
- tone
- existing_email_history

# Execution

1. Retrieve the canonical company record.
2. Retrieve the selected job.
3. Retrieve the selected resume.
4. Verify the employee/company association.
5. Identify relevant skills and experience.
6. Identify the actual referral request.
7. Generate a personalized subject.
8. Generate plain-text and HTML bodies.
9. Validate all factual claims.
10. Return the draft for policy validation.

# Restrictions

- Never invent employee relationships.
- Never fabricate mutual connections.
- Never claim the recipient has offered a referral.
- Never invent resume experience.
- Never invent job qualifications.
- Never send email directly.
- Never expose another recipient's email.

# Output

{
"subject": "...",
"body_text": "...",
"body_html": "...",
"personalization_evidence": [],
"warnings": [],
"status": "draft"
}
```

### 6.4 AI evaluation

Create an evaluation dataset with at least:

- 50 company/contact matching cases.
- 50 job matching cases.
- 50 resume matching cases.
- 50 email personalization cases.
- 50 reply classification cases.
- 30 suppression and safety cases.

Evaluate accuracy, factual grounding, duplicate prevention, policy compliance, latency and cost.

## 7. Frontend UI/UX specification

Build a complete campaign workspace with a seven-stage wizard and a separate analytics dashboard.

### Screen 1 — Campaign overview

**Referral Campaigns**
**Module design**

### Campaign workspace

Manage company referral outreach

### —

Total campaigns

### —

Messages sent

### —

Replies received

### —

Referrals confirmed

**Campaign list**
| Campaign | Status |
|---|---|
| Software Engineer II | Draft |
| Backend Engineer | Review |
| Product Engineer | Paused |

*Static design preview; live records will come from the API.*

### Screen 2 — Company selection

Requirements:

- Search existing companies.
- Filter by location and industry.
- Select multiple companies.
- View verified corporate domains.
- Show supplied employee counts.
- Display available vacancies.
- Prevent duplicate company associations.

### Screen 3 — Employee selection

**Employee recipient selection**

Illustrative recipient list
**All supplied employees**

| Employee | Company | Status |
|---|---|---|
| Rahul Sharma | Company A | Valid |
| Priya Das | Company A | Valid |
| Amit Kumar | Company B | Review |
| HR Team | Company B | Generic inbox |

---

**Selection policy**

Include all supplied employee email addresses, deduplicate globally within the campaign, and preserve company associations.

Exclude blocked, unsubscribed, invalid and already suppressed addresses. Show exclusions and reasons before campaign approval.

### Screen 4 — Job and resume matching

Features:

- Select one or multiple existing vacancies.
- Select an existing resume.
- Show skills matching.
- Display missing qualifications.
- Rank employees by relevance.
- Associate each contact with suitable jobs.
- Allow manual reassignment.

Example match score breakdown:

| Criterion | Weight |
|---|---:|
| Required skills | 35% |
| Relevant experience | 25% |
| Role alignment | 20% |
| Location | 10% |
| Other qualifications | 10% |

These are initial configurable weights, not validated hiring predictions. Show evidence and missing data alongside the score.

### Screen 5 — Email generation and editing

Features:

- Individual email preview.
- HTML and plain-text editing.
- Personalization variables.
- Resume attachment selection.
- Job URL insertion.
- Email signature.
- Template library.
- AI regenerate and edit.
- Preview as each recipient.
- Factual claim validation.

Personalization variables:

```text
{{first_name}}
{{full_name}}
{{company_name}}
{{job_title}}
{{job_location}}
{{job_url}}
{{relevant_experience}}
{{relevant_skills}}
{{resume_link}}
{{sender_name}}
```

Only resolve variables from verified records. Missing values should produce a warning rather than fabricated text.

### Screen 6 — Approval and sending

This is the most important screen.

Include:

- Gmail sender account.
- Total recipients.
- Valid addresses.
- Suppressed addresses.
- Duplicate addresses.
- Messages requiring edits.
- Approved messages.
- Automatic sending authorization.
- Sending policy.
- Rate-limit configuration.
- Final confirmation.
- Pause and cancel controls.

### Screen 7 — Follow-up management

Because you selected manual follow-ups:

- No automatic follow-up sequence is created by default.
- User creates each follow-up plan.
- AI may recommend a date and generate a draft.
- User approves each follow-up.
- Replies automatically mark outstanding reminders as no longer applicable.
- User can reschedule, cancel or edit reminders.

### Screen 8 — Campaign analytics

Display:

- Total recipients.
- Messages drafted.
- Messages approved.
- Messages sent.
- Provider-accepted messages.
- Bounced messages.
- Replies received.
- Positive replies.
- Referral offers.
- Confirmed referrals.
- Application progression.
- Pending follow-up tasks.

Do not use opens as the primary performance indicator.

## 8. Permissions and authorization

Implement the following permissions through your existing RBAC system.

| Permission | Action |
|---|---|
| `referral_campaigns.read` | View campaigns |
| `referral_campaigns.create` | Create campaigns |
| `referral_campaigns.update` | Edit campaigns |
| `referral_campaigns.recipients.manage` | Manage recipients |
| `referral_campaigns.messages.generate` | Generate drafts |
| `referral_campaigns.messages.approve` | Approve messages |
| `referral_campaigns.send.manual` | Send approved messages |
| `referral_campaigns.send.automatic` | Authorize automatic mode |
| `referral_campaigns.followups.manage` | Manage follow-ups |
| `referral_campaigns.analytics.read` | View analytics |
| `referral_campaigns.admin` | Configure module policies |

Automatic sending authorization must be separate from campaign creation and ordinary message approval.

All operations must verify workspace membership and mailbox ownership. Team members must not gain access to another user's connected Gmail account merely by sharing a campaign.

## 9. Security and compliance specification

### Gmail account security

Use the existing email-account service.

- OAuth 2.0 preferred for Gmail.
- App Password SMTP supported where configured.
- Encrypt credentials using AWS KMS or Secrets Manager.
- Never expose credentials to agents or frontend clients.
- Use the sender's authorized mailbox only.
- Track Gmail account permissions and connection status.
- Implement sending quotas and provider error handling.

### Campaign protection

Implement a centralized `CampaignSafetyPolicy` that checks:

1. Campaign authorization.
2. Workspace permissions.
3. Sender account ownership.
4. Recipient validity.
5. Recipient suppression.
6. Duplicate recipients.
7. Contact frequency.
8. Message factual accuracy.
9. Attachment safety.
10. Provider sending limits.
11. Unsubscribe and do-not-contact requests.
12. Campaign pause/cancellation state.

For employee outreach, ensure an appropriate lawful basis, transparency, applicable privacy and anti-spam compliance, and respect for recipient objections. Providing an email address does not automatically establish consent to unlimited marketing or repeated outreach.

### Audit events

Record:

```text
campaign.created
campaign.updated
campaign.approved
campaign.auto_send_authorized
recipient.imported
recipient.validated
recipient.suppressed
message.generated
message.edited
message.approved
message.send_requested
message.sent
message.failed
reply.detected
reply.classified
followup.created
followup.cancelled
referral.confirmed
campaign.paused
campaign.cancelled
```

Never put credentials, full message bodies or unnecessary personal data into audit logs.

## 10. Complete testing plan

Testing must happen module by module. Do not move to sending until recipient management, permissions and message generation have passed.

**Development and QA checklist**

### 1. Phase 2 — Recipient management
- Import employee email addresses
- Normalize and validate email addresses
- Associate contacts with companies
- Implement select-all behavior
- Implement duplicate and suppression checks

### 2. Phase 3 — Intelligence
- Implement company/job matching
- Implement resume-job matching
- Implement employee relevance scoring
- Implement AI email generation
- Validate personalization facts

### 3. Phase 4 — Email sending
- Connect existing Gmail sender
- Implement manual approval
- Implement authorized automatic mode
- Implement idempotent send queue
- Implement provider failure recovery

### 4. Phase 5 — Reply tracking
- Match Gmail threads
- Detect incoming responses
- Classify referral responses
- Update campaign status
- Connect Planner follow-up tasks

### 5. Phase 6 — Frontend
- Build campaign dashboard
- Build campaign wizard
- Build recipient management screen
- Build email editor and approval screen
- Build follow-up and analytics screens

### 6. Phase 7 — Production readiness
- Run security tests
- Run tenant isolation tests
- Run load tests
- Run recovery tests
- Deploy staging and conduct end-to-end QA

**Implementation progress**

****

---

### 10.1 Required automated tests

| Test category | Required scenarios |
|---|---|
| Unit tests | Status transitions, normalization, scoring |
| Database tests | Foreign keys, uniqueness, rollback |
| API tests | CRUD, permissions, validation |
| Integration tests | Gmail sending and IMAP reconciliation |
| AI tests | Email quality, grounding and classification |
| Security tests | Cross-workspace access and credential exposure |
| Worker tests | Retries, duplicate execution, worker crashes |
| Frontend tests | Wizard, editing, approval and cancellation |
| E2E tests | Complete campaign from creation to reply |
| Load tests | Large recipient lists and concurrent campaigns |

### 10.2 Critical failure scenarios

These must be explicitly tested:

- Gmail token expires during a campaign.
- SMTP succeeds but the worker crashes before saving the result.
- Two workers attempt to send the same message.
- Recipient email changes after campaign creation.
- Employee belongs to a different company than the supplied domain.
- Job vacancy is closed before sending.
- Resume is deleted or replaced.
- Recipient replies before the next follow-up.
- Campaign is paused while messages are queued.
- Gmail rejects messages due to quota limits.
- User loses workspace permissions during execution.
- Campaign is cancelled while a sending request is in progress.

### 10.3 Production acceptance criteria

The module is ready for production only when:

- No duplicate sends occur in tested retry and concurrency scenarios.
- Cross-workspace data access is blocked.
- Every sent email can be traced to an authorized campaign and recipient.
- Every automatic send has an auditable authorization.
- Replies correctly update conversation and campaign records.
- Follow-up reminders stop when an applicable reply arrives.
- Failed messages can be recovered without duplicate delivery.
- AI-generated messages contain no unsupported personal claims.
- All critical sending and authorization tests pass.

## 11. Deployment and monitoring

### Deployment components

| Component | Deployment |
|---|---|
| Next.js | Existing web hosting |
| FastAPI | Existing API runtime |
| PostgreSQL | Existing database |
| Redis | Existing Redis infrastructure |
| Celery workers | Dedicated worker runtime |
| S3 | Resume and attachment storage |
| Gmail | Existing email integration |
| AI agents | Existing orchestrator |

Do not run long-lived Celery workers or persistent IMAP connections inside short-lived Lambda functions. Keep background execution in an appropriate worker runtime.

### Monitoring metrics

Create a dedicated dashboard for:

- Queue depth.
- Message sending latency.
- Gmail authentication errors.
- Provider quota errors.
- Message retry counts.
- Failed messages.
- Reply processing latency.
- AI generation latency.
- AI token consumption.
- Campaign execution costs.
- Duplicate-send prevention events.

Set alerts for stalled queues, authentication failures, repeated sending failures and unexpected sending volume.

## 12. Development implementation order

I recommend the following implementation sequence.

| Priority | Deliverable | Dependency |
|---|---|---|
| P0 | Existing database and module audit | None |
| P0 | Campaign models and migrations | Database audit |
| P0 | Workspace permissions | Existing RBAC |
| P0 | Recipient management | Contacts and companies |
| P1 | Job and resume matching | Existing jobs and resumes |
| P1 | Email personalization | Matching |
| P1 | Manual approval and sending | Existing Gmail |
| P1 | Automatic sending policy | Sending engine |
| P1 | Reply detection | Existing email synchronization |
| P2 | Manual follow-up management | Reply tracking |
| P2 | Referral tracking | Contacts and jobs |
| P2 | Analytics and reporting | Campaign events |
| P2 | Production QA | All modules |

---

# 13. Master implementation prompt for your AI coding agent

Use this as the primary task prompt in your existing Claude Code / coding-agent environment.

<WritingBlock id="73192" variant="document"># MASTER IMPLEMENTATION PROMPT — JOB REFERRAL CAMPAIGN ENGINE

## Project

thekoushikdurgas.in — Existing Monorepo

## Objective

Implement a production-ready Job Referral Campaign Engine integrated into the existing platform.

This must be an extension of the existing system, not an independent application.

## Finalized product decisions

- Sending: Both manual approval and explicitly authorized automatic sending.
- Employee selection: All employee email addresses supplied by the user.
- Follow-up: Manually configured per campaign.
- Gmail: Reuse existing connected Gmail accounts.
- Companies: Reuse existing company database.
- Employees: Reuse existing employee/contact database.
- Jobs: Reuse existing job database.
- Resume: Reuse existing resume database.
- Workspaces: Use existing workspace and RBAC architecture.
- AI: Use existing central orchestrator and hybrid model routing.

## Existing technology architecture

- Frontend: Next.js + TypeScript.
- Backend: Python + FastAPI.
- Database: PostgreSQL.
- ORM and migrations: Existing SQLAlchemy models and Alembic.
- Background workers: Redis + Celery.
- Storage: AWS S3.
- API: REST, with existing GraphQL integration where applicable.
- Infrastructure: Docker and AWS.
- Frontend package management: pnpm/Turborepo.
- Python package management: uv.

## Phase 0 — Repository inspection

Before writing code:

1. Read root AGENTS.md, SKILLS.md, CLAUDE.md and existing agent instructions.
2. Inspect the complete monorepo.
3. Identify existing company, employee, contact, job, resume, email account, email message, thread, workspace and Planner models.
4. Identify existing Gmail OAuth, SMTP, IMAP and sending services.
5. Identify existing AI orchestrator and reusable skills.
6. Identify current database migration conventions.
7. Identify API authentication and authorization patterns.
8. Identify existing frontend components and design tokens.
9. Identify worker deployment architecture.
10. Create a dependency map and implementation plan.

Do not duplicate existing capabilities.

Do not rename or break existing APIs.

Do not create duplicate company, employee, job, resume or email records.

## Phase 1 — Database

Implement:

- referral_campaigns
- referral_campaign_companies
- referral_campaign_jobs
- referral_campaign_recipients
- referral_campaign_messages
- referral_campaign_sequences
- referral_campaign_approvals
- referral_campaign_events
- referral_campaign_suppressions
- referral_campaign_referrals
- referral_campaign_ai_runs
- referral_campaign_idempotency

Requirements:

- PostgreSQL.
- Alembic migrations.
- Correct existing foreign keys.
- Workspace isolation.
- Indexes and constraints.
- Transactional operations.
- Audit history.
- Reversible migrations.

## Phase 2 — Backend

Create the referral_campaigns FastAPI module.

Implement:

- Campaign CRUD.
- Company selection.
- Employee import.
- Recipient validation.
- Select-all supplied employee functionality.
- Duplicate detection.
- Suppression checks.
- Job association.
- Resume-job matching.
- Employee relevance scoring.
- Email draft generation.
- Approval workflows.
- Authorized automatic sending.
- Manual follow-up configuration.
- Reply tracking.
- Referral tracking.
- Analytics.

Implement Pydantic request and response schemas.

Use service, repository and policy layers.

Keep business logic outside API route handlers.

## Phase 3 — AI agents

Integrate:

1. Campaign Planner.
2. Recipient Manager.
3. Job Matching Agent.
4. Resume Matching Agent.
5. Employee Relevance Agent.
6. Email Personalization Agent.
7. Campaign Safety Agent.
8. Sending Controller.
9. Reply Intelligence Agent.
10. Follow-up Agent.
11. Referral Tracker.
12. Campaign Analytics Agent.

All agents must use authorized application tools.

Agents cannot bypass workspace permissions, approval policies or sending safeguards.

Every agent must have defined input/output schemas and evaluation tests.

## Phase 4 — Gmail

Reuse existing connected accounts.

Implement:

- Sender account selection.
- Gmail authentication validation.
- Individual personalized email sending.
- Message-ID persistence.
- Gmail Thread ID persistence.
- Sent folder reconciliation.
- Reply matching.
- Provider error handling.
- Quota management.
- Idempotent retries.
- Send audit events.

Do not expose account credentials to the frontend or AI prompts.

## Phase 5 — Sending modes

Implement three campaign execution modes:

A. Manual approval:
AI creates drafts; user approves before sending.

B. Authorized automatic:
User explicitly authorizes sending under defined campaign rules. Every message passes recipient and safety validation.

C. Both:
Allow manual and automatic execution within the same campaign, with explicit message-level execution mode.

Never send unapproved messages through the manual mode.

## Phase 6 — Recipient selection

Import all employee email addresses provided by the user.

Preserve:

- Employee ID.
- Contact ID.
- Company ID.
- Email address.
- Original source.
- Validation status.
- Selection status.

Deduplicate recipients.

Do not send to invalid, suppressed, blocked or opted-out recipients.

Do not expose recipient lists to other recipients.

## Phase 7 — Email personalization

Generate individual messages using verified:

- Employee information.
- Company information.
- Job information.
- Resume information.
- Relevant experience.
- Existing conversation history.

Support HTML and plain text.

Never fabricate personal relationships, qualifications or employee details.

Generate drafts first and apply the campaign's configured approval mode.

## Phase 8 — Follow-ups

Follow-up mode is manual.

Do not create an automatic default follow-up sequence.

Allow users to:

- Configure follow-up intervals.
- Prepare AI-generated reminders.
- Edit drafts.
- Approve messages.
- Schedule reminders.
- Cancel follow-ups.
- Reschedule tasks.

Incoming replies must automatically invalidate outstanding follow-ups where appropriate.

## Phase 9 — Frontend

Create:

- Campaign overview.
- Campaign creation wizard.
- Company selection.
- Employee selection.
- Job selection.
- Resume matching.
- Email generation and editing.
- Approval dashboard.
- Sending monitor.
- Follow-up manager.
- Reply inbox.
- Referral tracking.
- Campaign analytics.
- Campaign settings.

Use existing UI components and design tokens.

Ensure responsive desktop and mobile layouts.

Implement proper loading, empty, error and success states.

## Phase 10 — Testing

Implement unit, integration, API, frontend, AI, security and end-to-end tests.

Test:

- Duplicate prevention.
- Gmail failures.
- Concurrent sending.
- Worker restart.
- Campaign cancellation.
- Workspace isolation.
- Recipient suppression.
- Reply matching.
- Follow-up cancellation.
- AI factual grounding.
- Authorization bypass attempts.

Never use a real recipient or production Gmail account in automated tests.

Use mock providers and dedicated test mailboxes.

## Phase 11 — Documentation

Produce:

- README.md
- ARCHITECTURE.md
- DATABASE.md
- API.md
- AGENTS.md
- SKILLS.md
- UI_UX.md
- SECURITY.md
- TESTING.md
- DEPLOYMENT.md

Update root project documentation and skill manifests.

## Mandatory development workflow

1. Inspect the existing repository.
2. Produce an implementation dependency map.
3. Create a detailed TODO list.
4. Implement one phase at a time.
5. Run database migrations.
6. Run backend tests.
7. Run frontend tests.
8. Run AI evaluation tests.
9. Run end-to-end tests.
10. Review security and permissions.
11. Fix all critical failures.
12. Update documentation.
13. Prepare a staging deployment.
14. Obtain explicit production authorization before enabling real automatic sending.

## Deliverable requirements

At completion, provide:

- Modified file inventory.
- Database migration inventory.
- API endpoint inventory.
- AI agent and skill inventory.
- UI screen inventory.
- Test execution report.
- Known limitations.
- Deployment instructions.
- Production readiness assessment.

Do not claim an implementation or test is complete unless it has actually been implemented and executed successfully.

Begin with Phase 0. Do not skip repository inspection or invent existing database table names.</WritingBlock>

## 14. Definition of done

### Production readiness gates

**Database integration**
**Pending**

Existing records reused; migrations tested.

---

**Recipient management**
**Pending**

All supplied employees imported, deduplicated and validated.

---

**AI personalization**
**Pending**

Individual, factually grounded email drafts.

---

**Gmail integration**
**Pending**

Sending, reconciliation, retries and reply tracking.

---

**Campaign execution**
**Pending**

Both sending modes, authorization and auditability.

---

**Production QA**
**Pending**

Security, load, recovery and end-to-end tests.

**My implementation recommendation:** Start with Phase 0 and Phase 1, then build recipient management before AI generation or actual sending. The highest-risk areas are cross-workspace data isolation, Gmail duplicate-send prevention, and ensuring that every employee is correctly associated with their company and selected vacancy.

The specification and implementation prompt are prepared. They are not yet changes to your repository; actual implementation requires access to the current monorepo.
