"""Add ABAC attributes (department, wilaya_scope, clearance_level, permissions) to staff_users."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0010_staff_abac"
down_revision = "0009_staff_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "staff_users",
        sa.Column("department", sa.String(length=32), nullable=False, server_default="KYC_OPERATIONS"),
    )
    op.add_column(
        "staff_users",
        sa.Column("wilaya_scope", sa.String(length=128), nullable=False, server_default="ALL"),
    )
    op.add_column(
        "staff_users",
        sa.Column("clearance_level", sa.Integer(), nullable=False, server_default="2"),
    )
    op.add_column(
        "staff_users",
        sa.Column("permissions", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("staff_users", "permissions")
    op.drop_column("staff_users", "clearance_level")
    op.drop_column("staff_users", "wilaya_scope")
    op.drop_column("staff_users", "department")
