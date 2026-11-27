"""Add server-only liveness challenge state to kyc_sessions.

Revision ID: 0005_liveness_challenge
Revises: 0004_payment_replay_protection
Create Date: 2026-11-27
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0005_liveness_challenge"
down_revision = "0004_payment_replay_protection"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.add_column(sa.Column("liveness_challenge", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.drop_column("liveness_challenge")
