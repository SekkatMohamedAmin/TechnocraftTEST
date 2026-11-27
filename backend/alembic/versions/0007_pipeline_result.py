"""Add server-only pipeline_result (scores + stages) to kyc_sessions.

Revision ID: 0007_pipeline_result
Revises: 0006_enrollment_and_step_up
Create Date: 2026-11-27
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0007_pipeline_result"
down_revision = "0006_enrollment_and_step_up"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.add_column(sa.Column("pipeline_result", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("kyc_sessions") as batch_op:
        batch_op.drop_column("pipeline_result")
