"""Encrypted staff-visible biometric evidence (DEC-026).

Revision ID: 0012_biometric_evidence
Revises: 0011_transactions
Create Date: 2026-11-28
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0012_biometric_evidence"
down_revision = "0011_transactions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "biometric_evidence",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("subject_type", sa.String(length=32), nullable=False),
        sa.Column("subject_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("index", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(length=160), nullable=False),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_biometric_evidence_subject_id", "biometric_evidence", ["subject_id"])
    op.create_index("ix_biometric_evidence_expires_at", "biometric_evidence", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_biometric_evidence_expires_at", table_name="biometric_evidence")
    op.drop_index("ix_biometric_evidence_subject_id", table_name="biometric_evidence")
    op.drop_table("biometric_evidence")
