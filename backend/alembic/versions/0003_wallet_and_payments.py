"""Add wallets, payments, and general audit_events columns.

Revision ID: 0003_wallet_and_payments
Revises: 0002_add_session_owner
Create Date: 2026-11-27
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0003_wallet_and_payments"
down_revision = "0002_add_session_owner"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "wallets",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("owner_user_id", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("balance", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("balance >= 0", name="ck_wallets_non_negative_balance"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_user_id"),
    )
    op.create_index("ix_wallets_owner_user_id", "wallets", ["owner_user_id"], unique=True)

    op.create_table(
        "payments",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("payer_user_id", sa.String(length=64), nullable=False),
        sa.Column("wallet_id", sa.String(length=64), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("recipient_reference", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("authorization_method", sa.String(length=64), nullable=False),
        sa.Column("verification_session_id", sa.String(length=64), nullable=False),
        sa.Column("failure_reason", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_payments_payer_user_id", "payments", ["payer_user_id"], unique=False)
    op.create_index("ix_payments_wallet_id", "payments", ["wallet_id"], unique=False)
    op.create_index("ix_payments_verification_session_id", "payments", ["verification_session_id"], unique=False)

    with op.batch_alter_table("audit_events") as batch_op:
        batch_op.alter_column("session_id", existing_type=sa.String(length=64), nullable=True)
        batch_op.add_column(sa.Column("actor_user_id", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("resource_type", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("resource_id", sa.String(length=64), nullable=True))
        batch_op.create_index("ix_audit_events_actor_user_id", ["actor_user_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("audit_events") as batch_op:
        batch_op.drop_index("ix_audit_events_actor_user_id")
        batch_op.drop_column("resource_id")
        batch_op.drop_column("resource_type")
        batch_op.drop_column("actor_user_id")
        batch_op.alter_column("session_id", existing_type=sa.String(length=64), nullable=False)

    op.drop_index("ix_payments_verification_session_id", table_name="payments")
    op.drop_index("ix_payments_wallet_id", table_name="payments")
    op.drop_index("ix_payments_payer_user_id", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_wallets_owner_user_id", table_name="wallets")
    op.drop_table("wallets")
