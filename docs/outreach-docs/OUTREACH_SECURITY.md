# Outreach — Security, Privacy, and Sending Policy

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
