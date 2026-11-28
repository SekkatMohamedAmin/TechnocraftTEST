"""Add users and login_verifications tables for DEC-020 accounts & biometric login.

Revision ID: 0008_users_and_biometric_login
Revises: 0007_pipeline_result
Create Date: 2026-11-28
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0008_users_and_biometric_login"
down_revision = "0007_pipeline_result"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("customer_number", sa.String(length=32), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("full_name", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("failed_biometric_logins", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("customer_number"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_customer_number", "users", ["customer_number"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "login_verifications",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("template_id", sa.String(length=64), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("media_path", sa.String(length=256), nullable=True),
        sa.Column("media_sha256", sa.String(length=64), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["template_id"], ["biometric_templates.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_login_verifications_user_id", "login_verifications", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_login_verifications_user_id", table_name="login_verifications")
    op.drop_table("login_verifications")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_customer_number", table_name="users")
    op.drop_table("users")
