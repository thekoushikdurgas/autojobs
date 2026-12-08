# Outreach — Implementation Roadmap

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
