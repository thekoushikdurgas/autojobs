"""Add active profile flag and tailoring run autolink/PDF metadata columns.

Revision ID: 0003_forge_autolink_fields
Revises: 0002_resumeforge_tables
Create Date: 2026-11-28
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0003_forge_autolink_fields"
down_revision = "0002_resumeforge_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "verified_career_profiles",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "ix_verified_career_profiles_is_active",
        "verified_career_profiles",
        ["is_active"],
    )

    op.add_column(
        "tailoring_runs",
        sa.Column(
            "trigger_source",
            sa.String(length=32),
            nullable=False,
            server_default="manual",
        ),
    )
    op.add_column(
        "tailoring_runs",
        sa.Column("match_score_snapshot", sa.Float(), nullable=True),
    )
    op.add_column(
        "tailoring_runs",
        sa.Column("pdf_ready", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "tailoring_runs",
        sa.Column("pdf_page_count", sa.Integer(), nullable=True),
    )
    op.add_column(
        "tailoring_runs",
        sa.Column("compile_error", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_tailoring_runs_trigger_source",
        "tailoring_runs",
        ["trigger_source"],
    )


def downgrade() -> None:
    op.drop_index("ix_tailoring_runs_trigger_source", table_name="tailoring_runs")
    op.drop_column("tailoring_runs", "compile_error")
    op.drop_column("tailoring_runs", "pdf_page_count")
    op.drop_column("tailoring_runs", "pdf_ready")
    op.drop_column("tailoring_runs", "match_score_snapshot")
    op.drop_column("tailoring_runs", "trigger_source")

    op.drop_index("ix_verified_career_profiles_is_active", table_name="verified_career_profiles")
    op.drop_column("verified_career_profiles", "is_active")
