"""Add (resume_profile_id, total_score) index for score-sorted job lists.

Revision ID: 0009_jm_resume_score
Revises: 0008_campaign_max_match_score
Create Date: 2026-12-12
"""

from __future__ import annotations

from alembic import op

revision = "0009_jm_resume_score"
down_revision = "0008_campaign_max_match_score"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_job_match_resume_score "
        "ON job_matches (resume_profile_id, total_score)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_job_match_resume_score")
