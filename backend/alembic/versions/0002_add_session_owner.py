"""Add owner_user_id to kyc_sessions for server-derived session ownership.

Revision ID: 0002_add_session_owner
Revises: 0001_initial_kyc
Create Date: 2026-11-27
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_add_session_owner"
down_revision = "0001_initial_kyc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.add_column(
            sa.Column("owner_user_id", sa.String(length=64), nullable=False, server_default="legacy_unowned")
        )
        batch_op.create_index("ix_kyc_sessions_owner_user_id", ["owner_user_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.drop_index("ix_kyc_sessions_owner_user_id")
        batch_op.drop_column("owner_user_id")
