"""Add multi-sender account pool column and clean noisy generic associations.

Revision ID: 0007_multi_sender_and_cleanup
Revises: 0006_mail_and_outreach_tables
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0007_multi_sender_and_cleanup"
down_revision = "0006_mail_and_outreach_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "outreach_campaigns",
        sa.Column(
            "sender_account_ids_json",
            sa.JSON(),
            nullable=False,
            server_default="[]",
        ),
    )

    # Fix categories on previously synced bounce messages and prune generic unknown_domain noise.
    op.execute(
        sa.text(
            "UPDATE email_messages SET email_category = 'bounce' "
            "WHERE is_bounce IS TRUE AND (email_category IS NULL OR email_category = 'generic')"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM email_job_associations "
            "WHERE review_status = 'pending_review' "
            "AND company_id IS NULL "
            "AND job_posting_id IS NULL "
            "AND match_reason LIKE 'unknown_domain:%' "
            "AND (extracted_event_type IS NULL OR extracted_event_type = 'generic')"
        )
    )


def downgrade() -> None:
    op.drop_column("outreach_campaigns", "sender_account_ids_json")
