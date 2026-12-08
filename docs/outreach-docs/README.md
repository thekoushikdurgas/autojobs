# thekoushikdurgas.in — Outreach Documentation Pack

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
