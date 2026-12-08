# Outreach — Product Requirements Document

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
