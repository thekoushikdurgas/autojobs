# Outreach — Test Plan and Quality Strategy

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
