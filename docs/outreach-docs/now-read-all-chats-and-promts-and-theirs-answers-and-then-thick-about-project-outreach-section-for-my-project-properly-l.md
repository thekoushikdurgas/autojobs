# Outreach module — product analysis and V1 blueprint

The Outreach section of **thekoushikdurgas.in** should be designed as a relationship and opportunity management system, not simply an email campaign sender.

Its job is to help you identify relevant people and companies, understand the relationship, find a legitimate reason to contact them, prepare personalized communication, send through your connected accounts, manage replies and follow-ups, and convert conversations into outcomes such as job referrals, business opportunities, partnerships, or professional relationships.

The important distinction is that Outreach has **two related but separate workflows**:

1. **Relationship Outreach:** networking, reconnecting, warm introductions, and carefully targeted cold outreach.
2. **Job Referral Outreach:** finding qualifying jobs, identifying relevant employees at those companies, contacting them about referrals, and tracking the outcome.

They should share contacts, companies, conversations, email infrastructure, AI services, and analytics—but they should not be forced into one generic campaign workflow.

## 1. What the Outreach section should contain

I recommend organizing it into six connected areas:

### Outreach workspace

**People & relationships**
Contacts, relationship history, LinkedIn context, warm introductions

**Companies & opportunities**
Company intelligence, hiring signals, jobs, relevant employees

**Campaigns**
Networking, warm, cold, referral, business outreach

**Inbox & conversations**
Gmail threads, replies, intent classification, next actions

**Sequences & follow-ups**
Conditional follow-ups, schedules, approvals, stop conditions

**Analytics & outcomes**
Replies, referrals, meetings, interviews, opportunities

These areas should use one shared relationship database. For example, a person discovered through LinkedIn, imported from a company contact list, or found in an existing Gmail conversation should resolve to the same contact record—not create three disconnected records.

### Campaign types

Your earlier Outreach discussions identified three relationship-oriented campaign types. The job-referral workflow should be a fourth, specialized type.

| Campaign type | Purpose | Primary outcome |
|---|---|---|
| Networking | Build professional relationships | Connection and meaningful conversation |
| Warm outreach | Reconnect with people with genuine shared context | Re-engagement, introduction or opportunity |
| Cold outreach | Start a relevant conversation without an existing relationship | Response and qualified opportunity |
| Job referral | Contact relevant employees about qualifying vacancies | Referral, recruiter contact or interview |
| Business/partnership | Develop commercial or collaboration relationships | Meeting, partnership or lead |

**Important:** these campaign types should have different message strategies, follow-up rules, success metrics and approval policies.

## 2. The complete Outreach workflow

### End-to-end operating flow

- **Discover**
Find people, companies, jobs, existing conversations and professional connections from authorized sources.

- **Enrich**
Build a verified profile: current role, company, skills, relationship context, available contact channels and source evidence.

- **Score and qualify**
Evaluate relevance, relationship strength, opportunity fit, contact confidence and campaign eligibility.

- **Choose strategy**
Decide whether networking, warm, cold, referral or business outreach is appropriate.

- **Generate personalized message**
Use verified facts, relevant shared context and a clear reason for contacting this person.

- **Validate and authorize**
Check recipient, message, sender, frequency, suppression rules and required approval.

- **Send and monitor**
Send through connected accounts; record provider status, message ID and conversation thread.

- **Understand replies**
Classify responses, associate them with the correct person and campaign, and extract next actions.

- **Follow up or stop**
Schedule only when eligible. Stop on replies, objections, unsubscribe, bounce, suppression or expiry.

- **Track outcomes**
Record introductions, referrals, meetings, applications, interviews, partnerships and closed opportunities.

### A. People and relationship intelligence

Every contact should have a unified profile with:

- Name, verified email addresses and available contact channels.
- Current and historical company and job title.
- Skills, experience, professional interests and public profile links.
- LinkedIn connection context, where legitimately available.
- Shared education, former employers, projects, events or mutual contacts, where verified.
- Existing Gmail conversations and previous outreach history.
- Contact source, verification status, last verified date and confidence.
- Relationship classification: unknown, cold, warm, existing relationship, active conversation, do-not-contact.

The system should not label someone *warm* merely because they appear in a connection list. It should identify the actual shared context and explain the evidence behind the classification.

**LinkedIn integration:** provide a user-authorized connection flow and store only data the authorized integration is permitted to access. Do not assume that OAuth grants unrestricted access to all connections, followers, email addresses or their current employment. Where access is unavailable, allow user-provided exports or verified profile URLs, and label the source and verification level. Do not scrape around platform restrictions.

### B. Company intelligence

A company profile should consolidate:

- Company identity, website, industry, size and location.
- Existing company record and career-page URL.
- Current jobs and job posting dates.
- Employees and their current roles, with source and verification dates.
- Existing relationships with employees.
- Previous outreach and replies.
- Relevant hiring signals and business opportunities.

The employee list must distinguish between **all known employees**, **employees with supplied contact emails**, and **employees eligible for a particular campaign**. Your finalized referral workflow uses the employee email addresses you supply or already have stored; it should not silently treat every publicly discoverable employee as an authorized recipient.

### C. Contact and opportunity scoring

Avoid one opaque AI score. Store separate scores so the user can understand why a contact was selected.

| Score | What it measures |
|---|---|
| Relationship strength | How strong and recent the real shared relationship is |
| Professional relevance | How relevant the person's role and experience are |
| Company relevance | How relevant their company is to the opportunity |
| Contact confidence | Whether identity and contact information are verified |
| Opportunity fit | How well the opportunity matches the user's goals |
| Outreach eligibility | Whether policy, consent and campaign rules permit contact |

Every score should include supporting evidence, source, timestamp and model version. The user should be able to override a score with an audit entry.

## 3. Four main campaign workflows

### Workflow 1 — Networking

The objective is to build a professional relationship, not to ask every contact for a job.

Suggested sequence:

1. Identify a relevant professional and why their experience matters.
2. Prepare a short, contextual introduction.
3. Start a genuine conversation.
4. Share relevant work, learning or industry insights when appropriate.
5. Maintain a relationship timeline.
6. Detect an opportunity only when the conversation supports it.

Earlier planning considered a long-term relationship cadence such as week 1, week 3, month 2, month 4 and month 6. Treat that as a configurable nurturing strategy—not a permission to send repeated messages without checking whether contact is appropriate.

### Workflow 2 — Warm outreach

Warm outreach is for people with a real connection or shared history: former colleagues, managers, recruiters, alumni, interviewers, mutual contacts, communities, customers or vendors.

Before generating a message, the AI should answer:

- What is the genuine shared context?
- When and how did the relationship arise?
- What is the legitimate reason to reconnect now?
- What is the initial objective?
- Is a request appropriate in the first message, or should rapport be rebuilt first?

A useful sequence is reconnect → shared context → current update → relevant question → opportunity discussion, if appropriate.

### Workflow 3 — Cold outreach

Cold outreach should be researched and selective.

1. Identify a company or opportunity.
2. Find the correct recipient persona.
3. Check whether a warmer introduction exists first.
4. Verify company, role and contact evidence.
5. Connect the user's experience or offering to a specific company need.
6. Write a concise message with one clear next step.
7. Stop after a configured number of unanswered attempts or immediately after a negative response.

The objective is to earn a relevant response—not to send a generic job request to a large list.

### Workflow 4 — Job referral outreach

This is the most structured workflow because you have already specified concrete eligibility and scheduling rules.

### Finalized referral campaign rules

Resume match threshold

### 65%+

Job posting age

### 30 days

Discovery cadence

### 7 days

Campaign lifetime

### 30 days

---

**Eligibility**
- Job is active/open.
- Job posting date is within the preceding 30 days.
- Resume-to-job match score is at least 65%.
- Match evidence and model version are stored.
- The company and employee recipient records are available.
- Recipient passes contact, suppression and frequency checks.

---

**Execution**
- Discover qualifying jobs weekly.
- Contact eligible supplied employee email addresses through connected Gmail accounts.
- Prevent duplicate outreach to the same person for the same job, including across multiple Gmail accounts.
- Stop the campaign automatically 30 days after its start.
- Preserve campaign history after expiry.

There are two independent clocks:

- **Job eligibility clock:** the job must be no more than 30 days old when evaluated.
- **Campaign clock:** the campaign itself expires 30 days after it starts.

New jobs discovered in a weekly run can enter the campaign only while the campaign remains active. A new discovery must not reset the campaign's expiry date.

**Example of a referral workflow**

### Weekly job-to-referral process

**Job database**

Active jobs posted within 30 days

**Resume matcher**

Calculate match score and evidence; retain only scores of 65% or higher

**Company and employee resolver**

Match company → supplied employee contacts → existing relationship history

**Eligibility and message generation**

Check duplicates, sender limits, recipient status and message relevance

**Approval and Gmail delivery**

Manual approval or explicitly authorized automatic sending

**Reply and referral tracking**

Associate reply with thread, stop or schedule follow-up, record referral outcome

### Follow-up rules

Your latest instruction changed the earlier manual-follow-up-only approach. The current design should support automated, conditional follow-ups, with user-configurable approval where required.

| Timing | Action | Condition |
|---|---|---|
| Day 0 | Initial email | Eligible and authorized |
| Day 7 | First follow-up | No reply and all checks still pass |
| Day 14 | Second follow-up | Still no reply and still eligible |
| Day 21 | Optional final follow-up | Explicitly enabled and still eligible |

These are proposed default intervals based on the previous design, not a requirement to send every step. The sequence should be configurable.

**Immediately stop future messages when:**
- The recipient replies.
- The email bounces or is undeliverable.
- The recipient unsubscribes, objects or asks not to be contacted.
- The recipient becomes suppressed.
- The job closes or is no longer eligible.
- The campaign is paused, cancelled or expires.
- The sending account loses authorization or cannot safely send.

Follow-ups must be replies in the original Gmail thread. The system must never restart the initial email every week to the same recipient for the same job.

## 4. Shared technical architecture

The Outreach module should reuse the platform's existing services rather than introduce parallel databases for contacts, companies, email accounts or jobs.

### Outreach system architecture

**Next.js Outreach UI**

Dashboard · Contacts · Companies · Campaigns · Inbox · Analytics

**FastAPI Outreach API**

Authentication · Workspace access · Campaign orchestration · Validation

**AI services**
Research · Matching · Personalization · Reply classification

**Worker services**
Discovery · Schedules · Delivery · Follow-ups · Sync

**Shared PostgreSQL + Redis**

Canonical records · Campaign state · Queues · Idempotency · Audit events

---

**Existing platform integrations**

**Gmail**

OAuth, send, thread and reply sync

**LinkedIn**

Authorized profile and connection context

**Job intelligence**

Existing jobs and company career pages

**Resume service**

Resume versions and match evidence

### Recommended service boundaries

| Service | Responsibility |
|---|---|
| Contact service | Canonical people, email addresses, identities and relationship history |
| Company service | Company identity, employees, company profiles and career URLs |
| Job service | Job discovery, job status and posting dates |
| Resume/matching service | Resume versions, match score, evidence and model version |
| Email integration service | Existing connected Gmail accounts, OAuth tokens, threads and messages |
| Outreach service | Campaigns, sequences, recipients, eligibility and outcomes |
| AI orchestration service | Research, strategy, drafting, classification and decision support |
| Automation service | Weekly discovery, scheduled follow-ups, expiry and retries |
| Audit service | Approvals, sends, overrides, agent actions and administrative changes |

**Infrastructure fit:** Next.js + TypeScript, FastAPI, PostgreSQL, SQLAlchemy/Alembic, Redis and Celery are a reasonable implementation direction consistent with the existing project design. Persistent workers should run on a worker-capable runtime such as ECS or EC2; short-lived Lambda functions should not be treated as a permanent worker process.

## 5. Database design

The key design decision is to keep the existing platform's canonical entities and add Outreach-specific records that reference them.

### Shared records to reuse

- `users` and `workspaces`
- `companies`
- `employees` or canonical `contacts`
- `jobs`
- `resumes`
- `email_accounts`
- `messages` and `threads`
- `social_accounts`
- `tasks`
- `audit_logs`
- `ai_runs`

Actual table names and foreign keys must be inspected in the repository before migrations are written. The names below are proposed logical entities, not claims that those tables already exist.

### Outreach-specific tables

| Table | Purpose |
|---|---|
| `outreach_campaigns` | Campaign objective, type, workspace, status and lifetime |
| `outreach_campaign_members` | Contacts or companies included in a campaign |
| `outreach_recipients` | Recipient-level eligibility, status and campaign history |
| `outreach_sequences` | Message steps, delays and conditional rules |
| `outreach_messages` | Draft, approval, send state and provider references |
| `outreach_followup_instances` | Scheduled follow-ups and their stop conditions |
| `outreach_interactions` | Replies, meetings, introductions and other interactions |
| `outreach_relationship_events` | Relationship changes and interaction timeline |
| `outreach_contact_evidence` | Sources, verification and enrichment evidence |
| `outreach_scores` | Relevance, relationship and confidence scores |
| `outreach_suppressions` | Unsubscribe, objection, bounce and do-not-contact records |
| `outreach_approvals` | Approval requests, decisions and approvers |
| `outreach_outcomes` | Referral, interview, partnership, meeting and opportunity outcomes |
| `outreach_idempotency` | Prevent duplicate processing and sending |
| `outreach_campaign_runs` | Weekly discovery and campaign execution history |

For referral campaigns, add or specialize:

- `referral_campaign_job_matches`
- `referral_campaign_followup_instances`

Each job match should reference the canonical job and resume, with score, evidence, eligibility result, evaluation time and model version.

### Critical relationship model

A campaign recipient should not be identified only by an email string. The system needs:

- Workspace ID.
- Canonical contact ID.
- Normalized recipient email.
- Campaign ID.
- Job ID, when the campaign is job-related.
- Sending account ID.
- Gmail thread and message IDs, when available.
- Contact and campaign suppression status.
- Last initial contact time.
- Next follow-up time.
- Sequence step and delivery state.

The deduplication key should account for the same recipient, job and outreach purpose across all connected Gmail accounts. This is how the system avoids sending the same request from multiple accounts.

## 6. AI agent design

The Outreach module should use a central orchestrator with specialized agents. Agents recommend and prepare actions; policy enforcement and the sending service remain authoritative.

| Agent | Responsibility | Must produce |
|---|---|---|
| Outreach Planner | Plan campaign strategy and objectives | Campaign plan and rationale |
| Contact Research Agent | Enrich contact profiles | Source-backed profile |
| Company Intelligence Agent | Analyze companies and hiring signals | Company intelligence |
| Relationship Agent | Determine warm/cold status and shared context | Relationship evidence |
| Opportunity Agent | Find relevant jobs and business opportunities | Qualified opportunities |
| Resume Match Agent | Compare resume and job requirements | Score and evidence |
| Employee Relevance Agent | Determine which supplied employees are appropriate contacts | Ranked contact candidates |
| Personalization Agent | Draft contextual messages | Message draft and fact references |
| Safety & Policy Agent | Check permissions, suppression and policy | Allow, block or request approval |
| Sending Controller | Execute authorized delivery | Provider result and audit event |
| Reply Intelligence Agent | Classify and associate replies | Intent, sentiment and next action |
| Follow-up Agent | Prepare and schedule conditional follow-ups | Follow-up decision and due time |
| Referral Tracker Agent | Track referral and interview outcomes | Outcome timeline |
| Analytics Agent | Analyze campaign performance | Metrics and recommendations |

### Agent execution contract

Every agent action should return structured output with:

- `workspace_id`
- `entity_id`
- `action`
- `reason`
- `evidence`
- `confidence`
- `source_references`
- `proposed_changes`
- `requires_approval`
- `policy_check_id`

The agent must not have unrestricted database access or direct permission to bypass the campaign policy engine.

A useful rule is:

**AI proposes → policy validates → approval authorizes when required → execution service acts → audit records.**

This matters especially for sending email, changing contact status, modifying schedules and accessing private workspace data.

## 7. Gmail and conversation management

Gmail should be an integration with your existing email module, not a second mailbox system.

The Outreach module should be able to:

- Select an existing connected Gmail account.
- Verify that its authorization is still valid.
- Send a personalized message to one recipient by default.
- Save the Gmail message ID and thread ID.
- Sync inbound replies and associate them with the right contact and campaign.
- Continue follow-ups in the original thread.
- Track send acceptance, delivery errors, bounce and complaint events where available.
- Reconcile uncertain send outcomes before retrying.

A critical technical failure case: the Gmail provider may accept a message while your worker times out before recording the result. A naive retry can send a duplicate. Use an outbox, idempotency key, provider reconciliation and durable send state to prevent this.

### Conversation intelligence

For each incoming message, classify intent into categories such as:

- Positive interest.
- Referral offered.
- Request for resume or additional details.
- Request to apply through a link.
- Wants to schedule a call.
- Not the right contact.
- No current opportunity.
- Rejection or negative response.
- Unsubscribe or do-not-contact.
- Automatic reply or out-of-office.
- Unclear; human review required.

Then create a suggested action: respond, provide resume, schedule meeting, contact another person, update job status, record referral, pause campaign or close the conversation.

Do not rely on open tracking as the primary success metric; email privacy protections make open events unreliable.

## 8. UI and navigation design

The Outreach interface should be a dedicated workspace under the private dashboard.

**Outreach**
**V1 structure**

Active campaigns

### —

Pending approvals

### —

Replies to review

### —

Upcoming follow-ups

### —

---

### Navigation

Overview

People & Relationships

Companies

Campaigns

Conversations

Follow-ups

Analytics

Settings & Policies

---

**Campaign types**
Create new campaign

**Networking**
Relationship building

**Warm outreach**
Reconnect and engage

**Cold outreach**
Targeted introductions

**Job referrals**
Job-to-employee campaigns

### Important screens

1. **Overview:** active campaigns, pending approvals, replies requiring attention, upcoming follow-ups and recent outcomes.
2. **People:** searchable contacts, relationship history, evidence and source verification.
3. **Companies:** company profile, jobs, employees, known contacts and outreach history.
4. **Campaign builder:** choose campaign type, goal, audience, data sources, sender, sequence and expiry.
5. **Job referral campaign:** select resume, matching jobs, employee contacts, eligibility threshold, schedule and sending mode.
6. **Message studio:** AI-generated drafts, factual references, editable content and previews.
7. **Approval center:** approve, reject, edit or block individual messages and batches.
8. **Conversation inbox:** Gmail-thread view, contact history, reply classification and next actions.
9. **Follow-up manager:** scheduled, due, paused, cancelled and blocked follow-ups.
10. **Analytics:** delivery, response, referral and opportunity outcomes.
11. **Policy settings:** sender limits, workspace permissions, approval rules, suppression and campaign defaults.

## 9. Permissions, approval and safety model

Your existing platform decisions require personal and business workspaces, invited team members with role-based access, and AI execution of authorized workflows. Outreach must respect those boundaries.

Suggested permission keys:

| Permission | Capability |
|---|---|
| `outreach.read` | View Outreach records |
| `outreach.create` | Create campaigns |
| `outreach.contacts.manage` | Manage contacts and recipients |
| `outreach.research.run` | Run permitted enrichment |
| `outreach.messages.generate` | Generate drafts |
| `outreach.messages.approve` | Approve messages |
| `outreach.send.manual` | Manually initiate sending |
| `outreach.send.automatic` | Authorize automated sending |
| `outreach.followups.manage` | Manage sequences and follow-ups |
| `outreach.analytics.read` | View analytics |
| `outreach.admin` | Configure policies and integrations |

Manual approval and automatic sending must be separate modes:

- **Manual approval:** AI drafts and validates; an authorized person approves before sending.
- **Authorized automatic:** an authorized user explicitly enables automation for the campaign, with a recorded scope, sender, audience, schedule, limits and expiry.

Automatic authorization must not mean unrestricted AI access. The policy engine must still enforce the same recipient, suppression, frequency, job eligibility and account-level checks.

Also implement:
- Workspace isolation and least-privilege access.
- Encrypted OAuth credentials and secrets.
- Consent, lawful-purpose and do-not-contact tracking.
- Unsubscribe and objection handling.
- Sender quotas and rate limiting.
- Per-recipient frequency caps.
- Immutable audit records for sending and approvals.
- Data retention and deletion rules.
- Safe handling of external email content and prompt injection.

## 10. Analytics: measure outcomes, not just sends

The module should report metrics separately for each campaign type.

| Metric | Meaning |
|---|---|
| Eligible contacts | Recipients who passed campaign rules |
| Drafts approved | Messages authorized to send |
| Send acceptance | Provider accepted the send request |
| Delivery failures | Bounces and provider errors |
| Reply rate | Unique recipients who replied / delivered recipients |
| Positive reply rate | Positive replies / delivered recipients |
| Referral conversion | Confirmed referrals / eligible outreach recipients |
| Meeting conversion | Meetings booked / delivered recipients |
| Interview conversion | Interviews / referred or contacted candidates |
| Opportunity conversion | Qualified outcomes / campaign recipients |
| Follow-up conversion | Replies attributable to follow-up messages |
| Opt-out rate | Recipients who objected or unsubscribed |

For job referrals, also show:
- Jobs discovered.
- Jobs matching at least 65%.
- Jobs rejected by eligibility checks.
- Companies with supplied employee contacts.
- Unique eligible recipients.
- Duplicate sends prevented.
- Referrals received.
- Applications and interviews associated with referrals.

Use clear metric definitions and avoid counting one person multiple times simply because they received messages for several jobs.

## 11. Implementation roadmap

Build this in phases. The biggest risk is implementing AI message generation before the underlying contact, email and campaign records are reliable.

- **Phase 0 — Repository and integration audit**

- Inspect `AGENTS.md`, `SKILLS.md`, project documentation and monorepo structure.
- Identify existing contact, employee, company, job, resume and email models.
- Inspect Gmail OAuth, send, inbox sync and thread reconstruction.
- Inspect RBAC, workspace isolation, audit logging, AI orchestration and workers.
- Document what can be reused and what needs to be built.

**Must happen first**

- **Phase 1 — Shared Outreach foundation**

- Establish canonical contact and company relationships.
- Build Outreach campaign and recipient records.
- Add campaign lifecycle, statuses and activity history.
- Implement permissions, suppression and audit events.
- Build People, Companies and Campaigns screens.

- **Phase 2 — Gmail and conversation integration**

- Connect existing Gmail accounts.
- Send messages and persist provider identifiers.
- Sync replies and reconstruct threads.
- Implement idempotency and duplicate prevention.
- Build the conversation inbox.

- **Phase 3 — Job referral campaign V1**

- Integrate existing job and resume records.
- Enforce the 65% match threshold and 30-day job age.
- Resolve companies to supplied employee email addresses.
- Build weekly discovery and campaign expiry.
- Generate personalized referral messages.
- Implement manual approval and explicitly authorized automatic sending.

- **Phase 4 — Follow-up and reply intelligence**

- Implement conditional follow-up sequences.
- Associate follow-ups with the original Gmail thread.
- Classify replies and cancel follow-ups when required.
- Track referrals, interviews and other outcomes.

- **Phase 5 — Networking, warm and cold outreach**

- Build relationship scoring and evidence.
- Implement contact and company research.
- Add campaign-specific strategies and sequences.
- Add business and partnership outreach.

- **Phase 6 — LinkedIn and additional integrations**

- Implement authorized LinkedIn connection flows.
- Add permitted profile and connection data.
- Connect additional supported email providers through the shared email integration layer.
- Add user-assisted imports when provider APIs do not expose the requested data.

- **Phase 7 — Analytics, reliability and optimization**

- Build conversion dashboards.
- Add worker recovery and operational monitoring.
- Evaluate AI accuracy and personalization quality.
- Perform security, concurrency, quota and end-to-end testing.

## 12. Critical gaps to resolve before implementation

These are the decisions that should not be left to an AI coding agent to guess.

| Decision | Current position | What needs defining |
|---|---|---|
| Campaign scope | Personal and business workspaces | Which campaign types are available in each workspace |
| LinkedIn access | OAuth and professional context desired | Exact approved API scopes and accessible fields |
| Contact source | Existing records and user-supplied emails | Source precedence and verification rules |
| Multiple Gmail accounts | Reuse connected accounts | Sender selection, account rotation policy and per-account limits |
| Automatic sending | Explicitly authorized mode | Who can authorize it and how authorization is revoked |
| Manual approval | Supported | Individual message versus batch approval defaults |
| Follow-ups | Conditional automation | Default sequence per campaign type |
| Contact frequency | Duplicate prevention required | Maximum contacts per person across different campaigns |
| Job match | 65% threshold finalized | Match algorithm, score calibration and evidence requirements |
| Campaign expiry | 30 days finalized for referral campaigns | Whether other campaign types have different lifetimes |
| LinkedIn current employer | Desired enrichment | How stale or conflicting employment information is handled |
| Compliance | Suppression and unsubscribe required | Applicable legal basis, retention and workspace policy |

### My recommended defaults

These are implementation recommendations, not additional finalized user decisions:

1. One person should have one canonical contact identity per workspace, with multiple verified email addresses.
2. A contact's employment history should be time-aware; do not overwrite a historical employer when their current company changes.
3. A campaign should have an explicit objective, recipient scope, sender account, schedule, expiry and authorization record.
4. Default to one recipient per personalized email.
5. Use one shared suppression service across all Outreach campaign types.
6. Keep separate sequence templates for networking, warm, cold and referral outreach.
7. Treat an uncertain AI classification as requiring human review rather than automatically sending another email.
8. Make sender quotas and frequency limits configurable per provider and account.
9. Preserve all sent-message and approval history even when a campaign expires or is deleted from active views.
10. Do not automatically message an employee simply because their email address exists in the database; campaign eligibility and authorization must still pass.

## 13. What V1 should and should not include

To prevent scope from becoming too large, I would make the first release useful without attempting to automate every type of outreach immediately.

### V1 — Required

**Core release**
- Shared contacts and company records.
- Existing Gmail account integration.
- Campaign creation and management.
- Job referral workflow with 65% matching.
- Rolling 30-day job eligibility.
- Weekly discovery and fixed 30-day campaign expiry.
- Supplied employee email selection.
- Manual and explicitly authorized automatic sending.
- Thread-aware conditional follow-ups.
- Reply detection and suppression.
- Approval history, audit trail and campaign analytics.
- Workspace isolation and role-based access.

---

### V1.1 / V2 — Expansion

- Full networking and warm outreach automation.
- Advanced cold prospecting and company intelligence.
- LinkedIn data enrichment within approved API access.
- Relationship strength and opportunity scoring.
- Business partnerships and lead management.
- Advanced multi-channel orchestration.
- Predictive campaign analytics and strategy optimization.

## 14. Final product definition

I would define the Outreach module as:

> **Outreach is the relationship, communication and opportunity engine of thekoushikdurgas.in. It connects people, companies, jobs, professional relationships and communication accounts. It uses AI to research, qualify, personalize and manage outreach while enforcing workspace permissions, human authorization, communication policies and measurable outcomes.**

Its most important design principle is:

**One person, one relationship history, one conversation timeline, multiple campaign purposes.**

This prevents fragmented contact databases, repeated messages, conflicting employee information and disconnected campaign analytics.

The Job Referral Campaign Engine should be the first fully automated workflow inside Outreach because its requirements are already comparatively well defined. Networking, warm and cold outreach should then reuse its contact, Gmail, sequence, approval and conversation infrastructure.

### Recommended next implementation deliverable

The next concrete step should be a repository-aware **Outreach Technical Design Package** containing:

1. `OUTREACH_PRD.md` — product requirements and confirmed decisions.
2. `OUTREACH_ARCHITECTURE.md` — services, integrations and data flows.
3. `OUTREACH_DATABASE.md` — canonical entity mapping and proposed migrations.
4. `OUTREACH_API.md` — endpoints, schemas and event contracts.
5. `OUTREACH_AGENTS.md` — agent roles, tools, permissions and execution contracts.
6. `OUTREACH_SKILLS.md` — reusable agent skills.
7. `OUTREACH_UI_UX.md` — pages, components, states and interactions.
8. `OUTREACH_SECURITY.md` — workspace isolation, Gmail credentials, consent and sending controls.
9. `OUTREACH_TEST_PLAN.md` — unit, integration, failure-recovery and end-to-end tests.
10. `OUTREACH_IMPLEMENTATION_ROADMAP.md` — ordered implementation tasks and acceptance criteria.

**One important limitation:** this analysis consolidates the prior Outreach discussions and project decisions available to me; it has not inspected or changed the live monorepo. Actual table names, APIs, Gmail integration behavior and deployment configuration must be verified against the repository before implementation.

I can next turn this blueprint into the complete repository-ready Technical Design Package, with the Job Referral Campaign Engine as the first implementation milestone.
