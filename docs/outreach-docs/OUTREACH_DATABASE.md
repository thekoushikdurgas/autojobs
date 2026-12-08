# Outreach — Database Design

**Status:** Logical schema proposal. Inspect actual repository models before migrations.

## 1. Database rules

- Reuse canonical `users`, `workspaces`, `companies`, `contacts`/`employees`, `jobs`, `resumes`, `email_accounts`, `messages`, `threads`, and `audit_logs` where present.
- Outreach-specific tables reference canonical IDs.
- Every tenant-owned record includes `workspace_id` or derives it through a rigorously enforced parent relationship.
- Use UTC timestamps in storage and timezone-aware scheduling.
- Preserve source evidence and model versions for AI-derived facts/scores.
- Do not duplicate OAuth credentials or canonical email message storage.

## 2. Logical entity relationship diagram

```mermaid
erDiagram
    WORKSPACES ||--o{ OUTREACH_CAMPAIGNS : owns
    OUTREACH_CAMPAIGNS ||--o{ OUTREACH_CAMPAIGN_MEMBERS : includes
    OUTREACH_CAMPAIGNS ||--o{ OUTREACH_RECIPIENTS : targets
    CONTACTS ||--o{ OUTREACH_RECIPIENTS : receives
    COMPANIES ||--o{ OUTREACH_CAMPAIGN_COMPANIES : associated
    OUTREACH_CAMPAIGNS ||--o{ OUTREACH_SEQUENCES : configures
    OUTREACH_RECIPIENTS ||--o{ OUTREACH_MESSAGES : has
    OUTREACH_MESSAGES ||--o{ OUTREACH_APPROVALS : reviewed
    OUTREACH_RECIPIENTS ||--o{ OUTREACH_FOLLOWUP_INSTANCES : schedules
    OUTREACH_CAMPAIGNS ||--o{ OUTREACH_CAMPAIGN_RUNS : executes
    OUTREACH_CAMPAIGNS ||--o{ OUTREACH_OUTCOMES : produces
    CONTACTS ||--o{ OUTREACH_RELATIONSHIP_EVENTS : has
    CONTACTS ||--o{ OUTREACH_CONTACT_EVIDENCE : supported_by
    OUTREACH_CAMPAIGNS ||--o{ OUTREACH_IDEMPOTENCY : protects
    OUTREACH_CAMPAIGNS ||--o{ OUTREACH_SUPPRESSIONS : scopes
```

## 3. Proposed tables

### `outreach_campaigns`
Suggested columns:
- `id` UUID primary key
- `workspace_id` FK
- `name`, `campaign_type`, `objective`, `description`
- `status`
- `sending_mode` (`MANUAL_APPROVAL`, `AUTHORIZED_AUTOMATIC`)
- `timezone`
- `starts_at`, `started_at`, `expires_at`, `completed_at`
- `created_by`, `updated_by`
- `authorization_id` nullable FK/reference
- `policy_version`
- `created_at`, `updated_at`

For referral campaigns also store:
- `minimum_match_score` default 65
- `max_job_age_days` default 30
- `weekly_interval_days` default 7
- `last_discovery_at`, `next_discovery_at`
- `last_sending_run_at`

### `outreach_campaign_members`
Links canonical contacts/companies to a campaign. Include `member_type`, `contact_id`, `company_id`, `source`, `added_by`, `eligibility_state`, and timestamps. Enforce exactly one applicable entity reference according to member type.

### `outreach_recipients`
Recipient-level campaign state:
- `id`, `workspace_id`, `campaign_id`, `contact_id`
- `normalized_email`, `email_address_id` if canonical address entity exists
- `job_id` nullable
- `status`, `eligibility_result`, `eligibility_reason`
- `sender_email_account_id`
- `first_contacted_at`, `last_contacted_at`, `next_followup_at`
- `sequence_step`, `reply_received_at`, `suppressed_at`
- `created_at`, `updated_at`

Do not use email string as the only identity key. Normalize email for matching but retain a canonical contact/address reference.

### `outreach_sequences`
- `id`, `workspace_id`, `campaign_id`
- `step_number`, `step_type`
- `delay_days`, `enabled`
- `condition_json`
- `template_id` or versioned template reference
- `created_at`, `updated_at`

### `outreach_messages`
Prefer linking to the existing canonical message/thread records:
- `id`, `workspace_id`, `campaign_id`, `recipient_id`
- `canonical_message_id`, `canonical_thread_id`
- `sequence_step`, `message_kind`
- `status`, `subject_snapshot`, `body_reference` or approved content reference
- `sender_email_account_id`
- `provider_message_id`, `provider_thread_id`
- `approved_by`, `approved_at`
- `queued_at`, `sent_at`, `failed_at`
- `idempotency_key`
- `last_error_code`, `last_error_at`

Avoid storing a second authoritative copy of email content if the existing message store is canonical. Apply data minimization and access controls.

### `outreach_followup_instances`
- `id`, `workspace_id`, `campaign_id`, `recipient_id`
- `parent_message_id`, `canonical_thread_id`
- `sequence_step`, `due_at`, `status`
- `stop_reason`, `approval_required`
- `queued_at`, `sent_at`, `cancelled_at`
- `idempotency_key`

### `outreach_approvals`
- `id`, `workspace_id`, `campaign_id`
- `target_type`, `target_id`
- `requested_by`, `approver_id`
- `decision`, `decision_reason`
- `policy_snapshot`, `created_at`, `decided_at`

### `outreach_contact_evidence`
- `id`, `workspace_id`, `contact_id`
- `evidence_type`, `source_type`, `source_reference`
- `observed_value` or safely stored structured evidence
- `observed_at`, `verified_at`, `confidence`
- `expires_at`, `created_at`

### `outreach_scores`
- `id`, `workspace_id`, `contact_id`, `company_id`, `job_id`
- `score_type`, `score_value`
- `evidence_json`, `model_name`, `model_version`
- `evaluated_at`, `expires_at`

Use separate scores for relationship strength, professional relevance, company relevance, contact confidence, opportunity fit, and campaign eligibility.

### `outreach_relationship_events`
- `id`, `workspace_id`, `contact_id`
- `event_type`, `occurred_at`
- `source`, `related_company_id`, `related_campaign_id`
- `summary`, `evidence_reference`, `created_by`

### `outreach_suppressions`
- `id`, `workspace_id`
- `contact_id` nullable, `normalized_email` nullable
- `scope` (`WORKSPACE`, `CAMPAIGN`, or policy-defined scope)
- `reason` (`UNSUBSCRIBE`, `OBJECTION`, `BOUNCE`, `COMPLAINT`, `DO_NOT_CONTACT`, etc.)
- `source`, `created_at`, `created_by`, `expires_at` nullable

A suppression should apply according to the strictest relevant policy. Objections and do-not-contact requests should not be casually expired.

### `outreach_campaign_runs`
- `id`, `workspace_id`, `campaign_id`
- `run_type`, `scheduled_for`, `started_at`, `finished_at`
- `status`, `idempotency_key`
- `jobs_scanned`, `jobs_eligible`, `recipients_eligible`
- `messages_created`, `messages_sent`, `messages_blocked`
- `error_summary`, `worker_version`

### `outreach_outcomes`
- `id`, `workspace_id`, `campaign_id`, `recipient_id`
- `outcome_type`, `status`, `occurred_at`
- `related_job_id`, `related_company_id`
- `notes`, `source`, `created_by`

### `outreach_idempotency`
- `id`, `workspace_id`, `operation_type`
- `idempotency_key`, `entity_reference`
- `state`, `result_reference`, `created_at`, `expires_at`
- Unique constraint on `(workspace_id, operation_type, idempotency_key)`.

## 4. Referral-specific match records

### `referral_campaign_job_matches`
- `id`, `workspace_id`, `campaign_id`
- `job_id`, `resume_id`, `resume_version_id`
- `match_score` numeric
- `score_evidence_json`
- `model_name`, `model_version`
- `job_posted_at_snapshot`, `evaluated_at`
- `eligibility_status`, `ineligibility_reason`
- Unique constraint for campaign/job/resume-version evaluation identity as appropriate.

Store evidence explaining which requirements matched, partially matched, or did not match. A score alone is insufficient.

## 5. Important constraints and indexes

Recommended constraints:
- Unique idempotency key per workspace and operation.
- Unique initial outreach key for workspace + campaign purpose + recipient + job (job nullable semantics require a deliberate normalized key design).
- Unique follow-up step per recipient and sequence version.
- Check constraints for valid score range.
- Foreign keys to canonical records.
- Campaign expiry must be later than start.
- `normalized_email` must be normalized consistently.
- State transitions validated in application service and, where useful, DB constraints.

Recommended indexes:
- `(workspace_id, status, next_discovery_at)` on campaigns.
- `(workspace_id, campaign_id, status)` on recipients.
- `(workspace_id, due_at, status)` on follow-ups.
- `(workspace_id, contact_id, created_at)` on relationship events.
- `(workspace_id, normalized_email)` on suppressions.
- `(workspace_id, campaign_id, job_id, resume_id)` on referral matches.
- `(workspace_id, idempotency_key)` on send/idempotency operations.

## 6. Data lifecycle

- Campaign expiry stops execution; it does not delete records.
- Retention and deletion must follow the platform's privacy policy and applicable law.
- Keep audit metadata for security and accountability.
- Minimize retention of unnecessary profile and message content.
- When a canonical contact is deleted, apply the platform's established referential/deletion policy and preserve only legally/operationally required audit metadata.

## 7. Migration plan

1. Inspect current ORM models and database schema.
2. Map existing canonical entities and identify missing relationships.
3. Decide whether `employees` and `contacts` are one canonical model or linked models.
4. Add Outreach tables with foreign keys to existing records.
5. Backfill only from authorized, validated sources.
6. Add indexes and uniqueness constraints after checking existing duplicates.
7. Run migrations on a sanitized staging database.
8. Verify rollback and data-integrity behavior.
9. Never apply this logical schema verbatim without reconciliation.
