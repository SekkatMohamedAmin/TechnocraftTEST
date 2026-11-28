"""Add staff_users table and KYC manual-review columns (DEC-020).

Revision ID: 0009_staff_users
Revises: 0008_users_and_biometric_login
Create Date: 2026-11-28
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0009_staff_users"
down_revision = "0008_users_and_biometric_login"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "staff_users",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("password_hash", sa.String(length=256), nullable=False),
        sa.Column("totp_secret", sa.String(length=64), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )
    op.create_index("ix_staff_users_username", "staff_users", ["username"], unique=True)

    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.add_column(sa.Column("reviewed_by_staff_id", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("review_decision_note", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.drop_column("review_decision_note")
        batch_op.drop_column("reviewed_at")
        batch_op.drop_column("reviewed_by_staff_id")

    op.drop_index("ix_staff_users_username", table_name="staff_users")
    op.drop_table("staff_users")
