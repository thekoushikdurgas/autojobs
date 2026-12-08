# Outreach — Agent Skills Catalogue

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
