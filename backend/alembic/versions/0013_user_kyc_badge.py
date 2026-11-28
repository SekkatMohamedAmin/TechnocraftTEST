"""Add kyc_badge label to users for manual-review onboarding status.

Revision ID: 0013_user_kyc_badge
Revises: 0012_biometric_evidence
Create Date: 2026-11-28
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0013_user_kyc_badge"
down_revision = "0012_biometric_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("kyc_badge", sa.String(length=32), nullable=False, server_default="APPROVED"),
    )


def downgrade() -> None:
    op.drop_column("users", "kyc_badge")
