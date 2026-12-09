"""Add optional maximum_match_score band cap to outreach_campaigns.

Revision ID: 0008_campaign_max_match_score
Revises: 0007_multi_sender_and_cleanup
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0008_campaign_max_match_score"
down_revision = "0007_multi_sender_and_cleanup"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "outreach_campaigns",
        sa.Column("maximum_match_score", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("outreach_campaigns", "maximum_match_score")
