"""Add Mail Intelligence and Outreach Referral Engine tables.

Revision ID: 0006_mail_and_outreach_tables
Revises: 0005_telegram_command_logs
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0006_mail_and_outreach_tables"
down_revision = "0005_telegram_command_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. company_domains
    op.create_table(
        "company_domains",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("domain_type", sa.String(length=32), nullable=False, server_default="primary"),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("company_id", "domain", name="uq_company_domain"),
    )
    op.create_index("ix_company_domains_company_id", "company_domains", ["company_id"])
    op.create_index("ix_company_domains_domain", "company_domains", ["domain"])
    op.create_index(
        "ix_company_domains_verification_status", "company_domains", ["verification_status"]
    )
    op.create_index("ix_company_domains_is_active", "company_domains", ["is_active"])
    op.create_index(
        "ix_company_domains_domain_status",
        "company_domains",
        ["domain", "verification_status"],
    )

    # 2. email_accounts
    op.create_table(
        "email_accounts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "provider",
            sa.String(length=32),
            nullable=False,
            server_default="gmail_app_password",
        ),
        sa.Column("email_address", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column(
            "imap_host",
            sa.String(length=255),
            nullable=False,
            server_default="imap.gmail.com",
        ),
        sa.Column("imap_port", sa.Integer(), nullable=False, server_default="993"),
        sa.Column(
            "smtp_host",
            sa.String(length=255),
            nullable=False,
            server_default="smtp.gmail.com",
        ),
        sa.Column("smtp_port", sa.Integer(), nullable=False, server_default="465"),
        sa.Column("use_tls", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("encrypted_credential", sa.Text(), nullable=False),
        sa.Column("sync_window_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("daily_send_limit", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_id", "email_address", name="uq_owner_email_account"),
    )
    op.create_index("ix_email_accounts_owner_id", "email_accounts", ["owner_id"])
    op.create_index("ix_email_accounts_email_address", "email_accounts", ["email_address"])
    op.create_index("ix_email_accounts_status", "email_accounts", ["status"])

    # 3. email_sync_states
    op.create_table(
        "email_sync_states",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "email_account_id",
            sa.Integer(),
            sa.ForeignKey("email_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("folder_name", sa.String(length=160), nullable=False),
        sa.Column("uidvalidity", sa.Integer(), nullable=True),
        sa.Column("last_uid", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email_account_id", "folder_name", name="uq_account_sync_folder"),
    )
    op.create_index(
        "ix_email_sync_states_email_account_id", "email_sync_states", ["email_account_id"]
    )

    # 4. email_threads
    op.create_table(
        "email_threads",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "email_account_id",
            sa.Integer(),
            sa.ForeignKey("email_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("subject_normalized", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("provider_thread_id", sa.String(length=255), nullable=True),
        sa.Column("root_message_id", sa.String(length=512), nullable=True),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("message_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_email_threads_owner_id", "email_threads", ["owner_id"])
    op.create_index("ix_email_threads_email_account_id", "email_threads", ["email_account_id"])
    op.create_index("ix_email_threads_subject_normalized", "email_threads", ["subject_normalized"])
    op.create_index("ix_email_threads_provider_thread_id", "email_threads", ["provider_thread_id"])
    op.create_index("ix_email_threads_root_message_id", "email_threads", ["root_message_id"])
    op.create_index("ix_email_threads_last_message_at", "email_threads", ["last_message_at"])

    # 5. email_messages
    op.create_table(
        "email_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "email_account_id",
            sa.Integer(),
            sa.ForeignKey("email_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "thread_id",
            sa.Integer(),
            sa.ForeignKey("email_threads.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("folder_name", sa.String(length=160), nullable=False, server_default="INBOX"),
        sa.Column("imap_uid", sa.Integer(), nullable=True),
        sa.Column("rfc_message_id", sa.String(length=512), nullable=True),
        sa.Column("fallback_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("in_reply_to", sa.String(length=512), nullable=True),
        sa.Column("references_json", sa.JSON(), nullable=False),
        sa.Column("from_email", sa.String(length=320), nullable=False),
        sa.Column("from_name", sa.String(length=255), nullable=True),
        sa.Column("reply_to_email", sa.String(length=320), nullable=True),
        sa.Column("return_path_email", sa.String(length=320), nullable=True),
        sa.Column("subject", sa.String(length=1024), nullable=False, server_default=""),
        sa.Column("snippet", sa.String(length=400), nullable=False, server_default=""),
        sa.Column("body_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("body_html_sanitized", sa.Text(), nullable=True),
        sa.Column("raw_headers_json", sa.JSON(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_bounce", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_auto_reply", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "classification_status",
            sa.String(length=32),
            nullable=False,
            server_default="unclassified",
        ),
        sa.Column("email_category", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_email_messages_owner_id", "email_messages", ["owner_id"])
    op.create_index("ix_email_messages_email_account_id", "email_messages", ["email_account_id"])
    op.create_index("ix_email_messages_thread_id", "email_messages", ["thread_id"])
    op.create_index("ix_email_messages_direction", "email_messages", ["direction"])
    op.create_index("ix_email_messages_in_reply_to", "email_messages", ["in_reply_to"])
    op.create_index("ix_email_messages_from_email", "email_messages", ["from_email"])
    op.create_index("ix_email_messages_sent_at", "email_messages", ["sent_at"])
    op.create_index("ix_email_messages_received_at", "email_messages", ["received_at"])
    op.create_index("ix_email_messages_is_bounce", "email_messages", ["is_bounce"])
    op.create_index("ix_email_messages_email_category", "email_messages", ["email_category"])
    op.create_index(
        "ix_email_msg_account_fingerprint",
        "email_messages",
        ["email_account_id", "fallback_fingerprint"],
    )
    op.create_index(
        "uq_email_msg_rfc_id_not_null",
        "email_messages",
        ["owner_id", "email_account_id", "rfc_message_id"],
        unique=True,
        sqlite_where=sa.text("rfc_message_id IS NOT NULL"),
        postgresql_where=sa.text("rfc_message_id IS NOT NULL"),
    )

    # 6. email_participants
    op.create_table(
        "email_participants",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "email_message_id",
            sa.Integer(),
            sa.ForeignKey("email_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("email_address", sa.String(length=320), nullable=False),
        sa.Column("normalized_email", sa.String(length=320), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("domain", sa.String(length=255), nullable=False),
    )
    op.create_index("ix_email_participants_owner_id", "email_participants", ["owner_id"])
    op.create_index(
        "ix_email_participants_email_message_id", "email_participants", ["email_message_id"]
    )
    op.create_index("ix_email_participants_role", "email_participants", ["role"])
    op.create_index(
        "ix_email_participants_normalized_email", "email_participants", ["normalized_email"]
    )
    op.create_index("ix_email_participants_domain", "email_participants", ["domain"])

    # 7. email_attachments
    op.create_table(
        "email_attachments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "email_message_id",
            sa.Integer(),
            sa.ForeignKey("email_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(length=512), nullable=False),
        sa.Column(
            "content_type",
            sa.String(length=160),
            nullable=False,
            server_default="application/octet-stream",
        ),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("imap_part_id", sa.String(length=64), nullable=True),
        sa.Column("local_path", sa.String(length=1024), nullable=True),
    )
    op.create_index(
        "ix_email_attachments_email_message_id", "email_attachments", ["email_message_id"]
    )

    # 8. email_job_associations
    op.create_table(
        "email_job_associations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "email_message_id",
            sa.Integer(),
            sa.ForeignKey("email_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "job_posting_id",
            sa.Integer(),
            sa.ForeignKey("job_postings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("job_title_snapshot", sa.String(length=512), nullable=True),
        sa.Column("extracted_req_id", sa.String(length=120), nullable=True),
        sa.Column("extracted_event_type", sa.String(length=64), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("match_reason", sa.String(length=255), nullable=False, server_default=""),
        sa.Column(
            "review_status", sa.String(length=32), nullable=False, server_default="auto_linked"
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_email_job_associations_owner_id", "email_job_associations", ["owner_id"])
    op.create_index(
        "ix_email_job_associations_email_message_id",
        "email_job_associations",
        ["email_message_id"],
    )
    op.create_index(
        "ix_email_job_associations_company_id", "email_job_associations", ["company_id"]
    )
    op.create_index(
        "ix_email_job_associations_job_posting_id", "email_job_associations", ["job_posting_id"]
    )
    op.create_index(
        "ix_email_job_associations_review_status", "email_job_associations", ["review_status"]
    )

    # 9. contacts
    op.create_table(
        "contacts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("full_name", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("first_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("job_title", sa.String(length=255), nullable=True),
        sa.Column("department", sa.String(length=160), nullable=True),
        sa.Column("linkedin_url", sa.String(length=1024), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="user_supplied"),
        sa.Column(
            "eligibility_status", sa.String(length=32), nullable=False, server_default="verified"
        ),
        sa.Column(
            "relationship_label", sa.String(length=32), nullable=False, server_default="unknown"
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("last_contacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_contacts_owner_id", "contacts", ["owner_id"])
    op.create_index("ix_contacts_company_id", "contacts", ["company_id"])
    op.create_index("ix_contacts_source", "contacts", ["source"])
    op.create_index("ix_contacts_eligibility_status", "contacts", ["eligibility_status"])
    op.create_index("ix_contacts_relationship_label", "contacts", ["relationship_label"])

    # 10. contact_emails
    op.create_table(
        "contact_emails",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "contact_id",
            sa.Integer(),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("normalized_email", sa.String(length=320), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="verified",
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_id", "normalized_email", name="uq_owner_contact_email"),
    )
    op.create_index("ix_contact_emails_owner_id", "contact_emails", ["owner_id"])
    op.create_index("ix_contact_emails_contact_id", "contact_emails", ["contact_id"])
    op.create_index("ix_contact_emails_normalized_email", "contact_emails", ["normalized_email"])

    # 11. outreach_suppressions
    op.create_table(
        "outreach_suppressions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "contact_id",
            sa.Integer(),
            sa.ForeignKey("contacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("normalized_email", sa.String(length=320), nullable=False),
        sa.Column("reason", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False, server_default="manual"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_id", "normalized_email", name="uq_owner_suppression_email"),
    )
    op.create_index("ix_outreach_suppressions_owner_id", "outreach_suppressions", ["owner_id"])
    op.create_index(
        "ix_outreach_suppressions_contact_id", "outreach_suppressions", ["contact_id"]
    )
    op.create_index(
        "ix_outreach_suppressions_normalized_email",
        "outreach_suppressions",
        ["normalized_email"],
    )
    op.create_index("ix_outreach_suppressions_reason", "outreach_suppressions", ["reason"])

    # 12. outreach_contact_evidence
    op.create_table(
        "outreach_contact_evidence",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "contact_id",
            sa.Integer(),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("evidence_type", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("source_reference", sa.String(length=512), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_outreach_contact_evidence_owner_id", "outreach_contact_evidence", ["owner_id"]
    )
    op.create_index(
        "ix_outreach_contact_evidence_contact_id", "outreach_contact_evidence", ["contact_id"]
    )

    # 13. outreach_relationship_events
    op.create_table(
        "outreach_relationship_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "contact_id",
            sa.Integer(),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column(
            "related_company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("related_campaign_id", sa.Integer(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_outreach_relationship_events_owner_id",
        "outreach_relationship_events",
        ["owner_id"],
    )
    op.create_index(
        "ix_outreach_relationship_events_contact_id",
        "outreach_relationship_events",
        ["contact_id"],
    )
    op.create_index(
        "ix_outreach_relationship_events_event_type",
        "outreach_relationship_events",
        ["event_type"],
    )
    op.create_index(
        "ix_outreach_relationship_events_occurred_at",
        "outreach_relationship_events",
        ["occurred_at"],
    )

    # 14. outreach_campaigns
    op.create_table(
        "outreach_campaigns",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "campaign_type", sa.String(length=32), nullable=False, server_default="job_referral"
        ),
        sa.Column("objective", sa.Text(), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column(
            "sending_mode",
            sa.String(length=32),
            nullable=False,
            server_default="manual_approval",
        ),
        sa.Column(
            "sender_email_account_id",
            sa.Integer(),
            sa.ForeignKey("email_accounts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "resume_profile_id",
            sa.Integer(),
            sa.ForeignKey("resume_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "attach_tailored_pdf", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("minimum_match_score", sa.Float(), nullable=False, server_default="65.0"),
        sa.Column("max_job_age_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("weekly_interval_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("campaign_lifetime_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("recipient_cooldown_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column(
            "location_scope", sa.String(length=32), nullable=False, server_default="eligible_only"
        ),
        sa.Column(
            "target_all_matching_companies",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("followup_policy_json", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_discovery_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_discovery_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sending_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "auto_send_authorized", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("auto_send_authorized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("auto_send_revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("auto_send_daily_limit", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("policy_version", sa.String(length=32), nullable=False, server_default="v1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outreach_campaigns_owner_id", "outreach_campaigns", ["owner_id"])
    op.create_index(
        "ix_outreach_campaigns_campaign_type", "outreach_campaigns", ["campaign_type"]
    )
    op.create_index("ix_outreach_campaigns_status", "outreach_campaigns", ["status"])
    op.create_index("ix_outreach_campaigns_expires_at", "outreach_campaigns", ["expires_at"])
    op.create_index(
        "ix_outreach_campaigns_next_discovery_at",
        "outreach_campaigns",
        ["next_discovery_at"],
    )

    # 15. outreach_campaign_companies
    op.create_table(
        "outreach_campaign_companies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("outreach_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("campaign_id", "company_id", name="uq_outreach_campaign_company"),
    )
    op.create_index(
        "ix_outreach_campaign_companies_owner_id", "outreach_campaign_companies", ["owner_id"]
    )
    op.create_index(
        "ix_outreach_campaign_companies_campaign_id",
        "outreach_campaign_companies",
        ["campaign_id"],
    )
    op.create_index(
        "ix_outreach_campaign_companies_company_id",
        "outreach_campaign_companies",
        ["company_id"],
    )

    # 16. referral_campaign_job_matches
    op.create_table(
        "referral_campaign_job_matches",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("outreach_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "job_posting_id",
            sa.Integer(),
            sa.ForeignKey("job_postings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "resume_profile_id",
            sa.Integer(),
            sa.ForeignKey("resume_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "job_match_id",
            sa.Integer(),
            sa.ForeignKey("job_matches.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("match_score", sa.Float(), nullable=False),
        sa.Column("score_evidence_json", sa.JSON(), nullable=False),
        sa.Column("job_posted_at_snapshot", sa.DateTime(timezone=True), nullable=True),
        sa.Column("job_title_snapshot", sa.String(length=512), nullable=False, server_default=""),
        sa.Column(
            "company_name_snapshot", sa.String(length=200), nullable=False, server_default=""
        ),
        sa.Column("job_url_snapshot", sa.String(length=1024), nullable=True),
        sa.Column("eligibility_status", sa.String(length=32), nullable=False),
        sa.Column("ineligibility_reason", sa.String(length=255), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_referral_campaign_job_matches_owner_id",
        "referral_campaign_job_matches",
        ["owner_id"],
    )
    op.create_index(
        "ix_referral_campaign_job_matches_campaign_id",
        "referral_campaign_job_matches",
        ["campaign_id"],
    )
    op.create_index(
        "ix_referral_campaign_job_matches_job_posting_id",
        "referral_campaign_job_matches",
        ["job_posting_id"],
    )
    op.create_index(
        "ix_referral_campaign_job_matches_company_id",
        "referral_campaign_job_matches",
        ["company_id"],
    )
    op.create_index(
        "ix_referral_campaign_job_matches_eligibility_status",
        "referral_campaign_job_matches",
        ["eligibility_status"],
    )
    op.create_index(
        "uq_referral_campaign_job_not_null",
        "referral_campaign_job_matches",
        ["campaign_id", "job_posting_id"],
        unique=True,
        sqlite_where=sa.text("job_posting_id IS NOT NULL"),
        postgresql_where=sa.text("job_posting_id IS NOT NULL"),
    )

    # 17. outreach_recipients
    op.create_table(
        "outreach_recipients",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("outreach_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "contact_id",
            sa.Integer(),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("normalized_email", sa.String(length=320), nullable=False),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "selected_job_id",
            sa.Integer(),
            sa.ForeignKey("job_postings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("selected_job_title_snapshot", sa.String(length=512), nullable=True),
        sa.Column(
            "tailoring_run_id",
            sa.String(length=120),
            sa.ForeignKey("tailoring_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("eligibility_reason", sa.String(length=255), nullable=True),
        sa.Column("relevance_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column(
            "sender_email_account_id",
            sa.Integer(),
            sa.ForeignKey("email_accounts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "email_thread_id",
            sa.Integer(),
            sa.ForeignKey("email_threads.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("first_contacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_contacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_followup_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sequence_step", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reply_received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cooldown_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("campaign_id", "normalized_email", name="uq_campaign_recipient_email"),
    )
    op.create_index("ix_outreach_recipients_owner_id", "outreach_recipients", ["owner_id"])
    op.create_index("ix_outreach_recipients_campaign_id", "outreach_recipients", ["campaign_id"])
    op.create_index("ix_outreach_recipients_contact_id", "outreach_recipients", ["contact_id"])
    op.create_index(
        "ix_outreach_recipients_normalized_email", "outreach_recipients", ["normalized_email"]
    )
    op.create_index("ix_outreach_recipients_company_id", "outreach_recipients", ["company_id"])
    op.create_index(
        "ix_outreach_recipients_selected_job_id", "outreach_recipients", ["selected_job_id"]
    )
    op.create_index("ix_outreach_recipients_status", "outreach_recipients", ["status"])
    op.create_index(
        "ix_outreach_recipients_email_thread_id", "outreach_recipients", ["email_thread_id"]
    )
    op.create_index(
        "ix_outreach_recipients_cooldown_until", "outreach_recipients", ["cooldown_until"]
    )

    # 18. outreach_messages
    op.create_table(
        "outreach_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("outreach_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipient_id",
            sa.Integer(),
            sa.ForeignKey("outreach_recipients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "email_account_id",
            sa.Integer(),
            sa.ForeignKey("email_accounts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "email_thread_id",
            sa.Integer(),
            sa.ForeignKey("email_threads.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "email_message_id",
            sa.Integer(),
            sa.ForeignKey("email_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "job_posting_id",
            sa.Integer(),
            sa.ForeignKey("job_postings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "tailoring_run_id",
            sa.String(length=120),
            sa.ForeignKey("tailoring_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sequence_step", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("message_kind", sa.String(length=32), nullable=False, server_default="initial"),
        sa.Column(
            "execution_mode",
            sa.String(length=32),
            nullable=False,
            server_default="manual_approval",
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("subject", sa.String(length=1024), nullable=False, server_default=""),
        sa.Column("body_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("body_html", sa.Text(), nullable=True),
        sa.Column("fact_refs_json", sa.JSON(), nullable=False),
        sa.Column("warnings_json", sa.JSON(), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("rfc_message_id", sa.String(length=512), nullable=True),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False, unique=True),
        sa.Column(
            "approved_by_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outreach_messages_owner_id", "outreach_messages", ["owner_id"])
    op.create_index("ix_outreach_messages_campaign_id", "outreach_messages", ["campaign_id"])
    op.create_index("ix_outreach_messages_recipient_id", "outreach_messages", ["recipient_id"])
    op.create_index(
        "ix_outreach_messages_email_account_id", "outreach_messages", ["email_account_id"]
    )
    op.create_index(
        "ix_outreach_messages_email_thread_id", "outreach_messages", ["email_thread_id"]
    )
    op.create_index("ix_outreach_messages_status", "outreach_messages", ["status"])
    op.create_index("ix_outreach_messages_next_retry_at", "outreach_messages", ["next_retry_at"])

    # 19. outreach_followups
    op.create_table(
        "outreach_followups",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("outreach_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipient_id",
            sa.Integer(),
            sa.ForeignKey("outreach_recipients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parent_outreach_message_id",
            sa.Integer(),
            sa.ForeignKey("outreach_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "email_thread_id",
            sa.Integer(),
            sa.ForeignKey("email_threads.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sequence_step", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="planned"),
        sa.Column("stop_reason", sa.String(length=120), nullable=True),
        sa.Column("approval_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "outreach_message_id",
            sa.Integer(),
            sa.ForeignKey("outreach_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False, unique=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("recipient_id", "sequence_step", name="uq_recipient_followup_step"),
    )
    op.create_index("ix_outreach_followups_owner_id", "outreach_followups", ["owner_id"])
    op.create_index("ix_outreach_followups_campaign_id", "outreach_followups", ["campaign_id"])
    op.create_index("ix_outreach_followups_recipient_id", "outreach_followups", ["recipient_id"])
    op.create_index(
        "ix_outreach_followups_email_thread_id", "outreach_followups", ["email_thread_id"]
    )
    op.create_index("ix_outreach_followups_due_at", "outreach_followups", ["due_at"])
    op.create_index("ix_outreach_followups_status", "outreach_followups", ["status"])

    # 20. outreach_approvals
    op.create_table(
        "outreach_approvals",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("outreach_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_type", sa.String(length=32), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=True),
        sa.Column(
            "approver_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=True),
        sa.Column("policy_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outreach_approvals_owner_id", "outreach_approvals", ["owner_id"])
    op.create_index("ix_outreach_approvals_campaign_id", "outreach_approvals", ["campaign_id"])
    op.create_index("ix_outreach_approvals_decided_at", "outreach_approvals", ["decided_at"])

    # 21. outreach_outcomes
    op.create_table(
        "outreach_outcomes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("outreach_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipient_id",
            sa.Integer(),
            sa.ForeignKey("outreach_recipients.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "contact_id",
            sa.Integer(),
            sa.ForeignKey("contacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "job_posting_id",
            sa.Integer(),
            sa.ForeignKey("job_postings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "tailoring_run_id",
            sa.String(length=120),
            sa.ForeignKey("tailoring_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("outcome_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="recorded"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outreach_outcomes_owner_id", "outreach_outcomes", ["owner_id"])
    op.create_index("ix_outreach_outcomes_campaign_id", "outreach_outcomes", ["campaign_id"])
    op.create_index("ix_outreach_outcomes_outcome_type", "outreach_outcomes", ["outcome_type"])
    op.create_index("ix_outreach_outcomes_occurred_at", "outreach_outcomes", ["occurred_at"])

    # 22. outreach_campaign_runs
    op.create_table(
        "outreach_campaign_runs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("outreach_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("run_type", sa.String(length=32), nullable=False, server_default="discovery"),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="running"),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False, unique=True),
        sa.Column("jobs_scanned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jobs_eligible", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recipients_eligible", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("messages_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("messages_sent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("messages_blocked", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_summary", sa.Text(), nullable=True),
    )
    op.create_index("ix_outreach_campaign_runs_owner_id", "outreach_campaign_runs", ["owner_id"])
    op.create_index(
        "ix_outreach_campaign_runs_campaign_id", "outreach_campaign_runs", ["campaign_id"]
    )
    op.create_index("ix_outreach_campaign_runs_status", "outreach_campaign_runs", ["status"])

    # 23. outreach_idempotency
    op.create_table(
        "outreach_idempotency",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("operation_type", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("entity_ref", sa.String(length=120), nullable=True),
        sa.Column("state", sa.String(length=32), nullable=False, server_default="completed"),
        sa.Column("result_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "owner_id", "operation_type", "idempotency_key", name="uq_outreach_idempotency"
        ),
    )
    op.create_index("ix_outreach_idempotency_owner_id", "outreach_idempotency", ["owner_id"])

    # 24. outreach_audit_logs
    op.create_table(
        "outreach_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("outreach_campaigns.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=120), nullable=True),
        sa.Column("summary", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outreach_audit_logs_owner_id", "outreach_audit_logs", ["owner_id"])
    op.create_index(
        "ix_outreach_audit_logs_campaign_id", "outreach_audit_logs", ["campaign_id"]
    )
    op.create_index(
        "ix_outreach_audit_logs_event_type", "outreach_audit_logs", ["event_type"]
    )
    op.create_index(
        "ix_outreach_audit_logs_created_at", "outreach_audit_logs", ["created_at"]
    )


def downgrade() -> None:
    for tbl in (
        "outreach_audit_logs",
        "outreach_idempotency",
        "outreach_campaign_runs",
        "outreach_outcomes",
        "outreach_approvals",
        "outreach_followups",
        "outreach_messages",
        "outreach_recipients",
        "referral_campaign_job_matches",
        "outreach_campaign_companies",
        "outreach_campaigns",
        "outreach_relationship_events",
        "outreach_contact_evidence",
        "outreach_suppressions",
        "contact_emails",
        "contacts",
        "email_job_associations",
        "email_attachments",
        "email_participants",
        "email_messages",
        "email_threads",
        "email_sync_states",
        "email_accounts",
        "company_domains",
    ):
        op.drop_table(tbl)
