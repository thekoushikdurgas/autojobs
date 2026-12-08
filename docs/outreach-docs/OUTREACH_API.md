# Outreach — API Specification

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
