"""Add multi-user auth fields (role, email, full_name), notification owner_id, and user_settings.

Revision ID: 0004_multi_user_auth
Revises: 0003_forge_autolink_fields
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0004_multi_user_auth"
down_revision = "0003_forge_autolink_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend admin_users with multi-user profile & RBAC role fields
    op.add_column("admin_users", sa.Column("email", sa.String(length=255), nullable=True))
    op.add_column("admin_users", sa.Column("full_name", sa.String(length=160), nullable=True))
    op.add_column(
        "admin_users",
        sa.Column("role", sa.String(length=32), nullable=False, server_default="user"),
    )
    op.create_index("ix_admin_users_email", "admin_users", ["email"], unique=True)
    op.create_index("ix_admin_users_role", "admin_users", ["role"])

    # Backfill existing single-admin accounts as role='admin'
    op.execute(sa.text("UPDATE admin_users SET role = 'admin'"))

    # 2. Add owner_id to notification_outbox and notification_logs
    op.add_column(
        "notification_outbox",
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index("ix_notification_outbox_owner_id", "notification_outbox", ["owner_id"])

    op.add_column(
        "notification_logs",
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index("ix_notification_logs_owner_id", "notification_logs", ["owner_id"])

    # Backfill legacy null owner_id rows to the earliest existing admin user
    op.execute(
        sa.text(
            "UPDATE notification_outbox SET owner_id = (SELECT MIN(id) FROM admin_users) "
            "WHERE owner_id IS NULL"
        )
    )
    op.execute(
        sa.text(
            "UPDATE notification_logs SET owner_id = (SELECT MIN(id) FROM admin_users) "
            "WHERE owner_id IS NULL"
        )
    )
    op.execute(
        sa.text(
            "UPDATE resume_profiles SET owner_id = (SELECT MIN(id) FROM admin_users) "
            "WHERE owner_id IS NULL"
        )
    )
    op.execute(
        sa.text(
            "UPDATE verified_career_profiles SET owner_id = (SELECT MIN(id) FROM admin_users) "
            "WHERE owner_id IS NULL"
        )
    )
    op.execute(
        sa.text(
            "UPDATE tailoring_runs SET owner_id = (SELECT MIN(id) FROM admin_users) "
            "WHERE owner_id IS NULL"
        )
    )

    # 3. Create per-user settings table
    op.create_table(
        "user_settings",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("key", sa.String(length=128), primary_key=True),
        sa.Column("value_json", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("user_settings")

    op.drop_index("ix_notification_logs_owner_id", table_name="notification_logs")
    op.drop_column("notification_logs", "owner_id")

    op.drop_index("ix_notification_outbox_owner_id", table_name="notification_outbox")
    op.drop_column("notification_outbox", "owner_id")

    op.drop_index("ix_admin_users_role", table_name="admin_users")
    op.drop_index("ix_admin_users_email", table_name="admin_users")
    op.drop_column("admin_users", "role")
    op.drop_column("admin_users", "full_name")
    op.drop_column("admin_users", "email")
