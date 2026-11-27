"""Add document media, enrollment, biometric templates and payment step-up verifications.

Revision ID: 0006_enrollment_and_step_up
Revises: 0005_liveness_challenge
Create Date: 2026-11-27
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0006_enrollment_and_step_up"
down_revision = "0005_liveness_challenge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.add_column(sa.Column("document_media", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("enrollment_embedding", sa.LargeBinary(), nullable=True))

    op.create_table(
        "biometric_templates",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("owner_user_id", sa.String(length=64), nullable=False),
        sa.Column("embedding", sa.LargeBinary(), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("source_session_id", sa.String(length=64), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_biometric_templates_owner_user_id", "biometric_templates", ["owner_user_id"])

    op.create_table(
        "payment_verifications",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("owner_user_id", sa.String(length=64), nullable=False),
        sa.Column("template_id", sa.String(length=64), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("recipient_reference", sa.String(length=128), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_by_payment_id", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_payment_verifications_owner_user_id", "payment_verifications", ["owner_user_id"])


def downgrade() -> None:
    op.drop_index("ix_payment_verifications_owner_user_id", table_name="payment_verifications")
    op.drop_table("payment_verifications")
    op.drop_index("ix_biometric_templates_owner_user_id", table_name="biometric_templates")
    op.drop_table("biometric_templates")
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.drop_column("enrollment_embedding")
        batch_op.drop_column("document_media")
