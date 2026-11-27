"""Add payment replay-protection columns to kyc_sessions.

Revision ID: 0004_payment_replay_protection
Revises: 0003_wallet_and_payments
Create Date: 2026-11-27
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0004_payment_replay_protection"
down_revision = "0003_wallet_and_payments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.add_column(sa.Column("payment_consumed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("payment_consumed_by_payment_id", sa.String(length=64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.drop_column("payment_consumed_by_payment_id")
        batch_op.drop_column("payment_consumed_at")
