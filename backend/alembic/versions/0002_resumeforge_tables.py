"""Add ResumeForge verified_career_profiles and tailoring_runs tables.

Revision ID: 0002_resumeforge_tables
Revises: 0001_initial_schema
Create Date: 2026-11-28
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0002_resumeforge_tables"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "verified_career_profiles",
        sa.Column("id", sa.String(length=120), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("candidate_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("profile_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["admin_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_verified_career_profiles_owner_id",
        "verified_career_profiles",
        ["owner_id"],
    )

    op.create_table(
        "tailoring_runs",
        sa.Column("id", sa.String(length=120), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=True),
        sa.Column("profile_id", sa.String(length=120), nullable=True),
        sa.Column("job_posting_id", sa.Integer(), nullable=True),
        sa.Column("company", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("title", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("source_url", sa.String(length=1024), nullable=False, server_default=""),
        sa.Column(
            "application_status",
            sa.String(length=32),
            nullable=False,
            server_default="Saved",
        ),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("run_status", sa.String(length=32), nullable=False, server_default="running"),
        sa.Column("current_stage", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("model_used", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("coverage_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("quality_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("factual_status", sa.String(length=32), nullable=False, server_default="PASS"),
        sa.Column("passes_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("events_json", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["admin_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["profile_id"], ["verified_career_profiles.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["job_posting_id"], ["job_postings.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tailoring_runs_owner_id", "tailoring_runs", ["owner_id"])
    op.create_index("ix_tailoring_runs_profile_id", "tailoring_runs", ["profile_id"])
    op.create_index("ix_tailoring_runs_job_posting_id", "tailoring_runs", ["job_posting_id"])
    op.create_index(
        "ix_tailoring_runs_application_status", "tailoring_runs", ["application_status"]
    )
    op.create_index("ix_tailoring_runs_run_status", "tailoring_runs", ["run_status"])
    op.create_index("ix_tailoring_runs_created_at", "tailoring_runs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_tailoring_runs_created_at", table_name="tailoring_runs")
    op.drop_index("ix_tailoring_runs_run_status", table_name="tailoring_runs")
    op.drop_index("ix_tailoring_runs_application_status", table_name="tailoring_runs")
    op.drop_index("ix_tailoring_runs_job_posting_id", table_name="tailoring_runs")
    op.drop_index("ix_tailoring_runs_profile_id", table_name="tailoring_runs")
    op.drop_index("ix_tailoring_runs_owner_id", table_name="tailoring_runs")
    op.drop_table("tailoring_runs")
    op.drop_index("ix_verified_career_profiles_owner_id", table_name="verified_career_profiles")
    op.drop_table("verified_career_profiles")
