"""Add telegram_command_logs table for interactive Telegram command history.

Revision ID: 0005_telegram_command_logs
Revises: 0004_multi_user_auth
Create Date: 2026-11-30
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0005_telegram_command_logs"
down_revision = "0004_multi_user_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "telegram_command_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("chat_id", sa.String(length=64), nullable=False),
        sa.Column("command", sa.String(length=64), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ok"),
        sa.Column("replies_sent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("response_preview", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_telegram_command_logs_owner_id", "telegram_command_logs", ["owner_id"])
    op.create_index("ix_telegram_command_logs_chat_id", "telegram_command_logs", ["chat_id"])
    op.create_index("ix_telegram_command_logs_command", "telegram_command_logs", ["command"])
    op.create_index("ix_telegram_command_logs_status", "telegram_command_logs", ["status"])
    op.create_index("ix_telegram_command_logs_created_at", "telegram_command_logs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_telegram_command_logs_created_at", table_name="telegram_command_logs")
    op.drop_index("ix_telegram_command_logs_status", table_name="telegram_command_logs")
    op.drop_index("ix_telegram_command_logs_command", table_name="telegram_command_logs")
    op.drop_index("ix_telegram_command_logs_chat_id", table_name="telegram_command_logs")
    op.drop_index("ix_telegram_command_logs_owner_id", table_name="telegram_command_logs")
    op.drop_table("telegram_command_logs")
