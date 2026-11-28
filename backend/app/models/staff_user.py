"""Staff reviewer/admin ORM model with ABAC attributes (DEC-020)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

ROLE_DEFAULT_PERMISSIONS: dict[str, list[str]] = {
    "ADMIN": [
        "kyc:read",
        "kyc:decide",
        "ai_scores:read",
        "documents:inspect",
        "logins:read",
        "audit:read",
        "users:unlock",
        "staff:manage",
        "evidence:read",
        "accounts:read",
        "transactions:read",
    ],
    "SUPERVISOR": [
        "kyc:read",
        "kyc:decide",
        "ai_scores:read",
        "documents:inspect",
        "logins:read",
        "audit:read",
        "users:unlock",
        "evidence:read",
        "accounts:read",
        "transactions:read",
    ],
    "REVIEWER": [
        "kyc:read",
        "kyc:decide",
        "ai_scores:read",
        "documents:inspect",
        "logins:read",
        "audit:read",
        "evidence:read",
        "accounts:read",
    ],
    "AUDITOR": [
        "kyc:read",
        "documents:inspect",
        "logins:read",
        "audit:read",
        "accounts:read",
        "transactions:read",
    ],
}

ROLE_DEFAULT_CLEARANCE: dict[str, int] = {
    "ADMIN": 3,
    "SUPERVISOR": 3,
    "REVIEWER": 2,
    "AUDITOR": 1,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class StaffUser(Base):
    """CLI/Admin-provisioned bank staff account with ABAC attributes + scrypt + TOTP."""

    __tablename__ = "staff_users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="REVIEWER")  # ADMIN | SUPERVISOR | REVIEWER | AUDITOR
    department: Mapped[str] = mapped_column(String(32), nullable=False, default="KYC_OPERATIONS")
    wilaya_scope: Mapped[str] = mapped_column(String(128), nullable=False, default="ALL")
    clearance_level: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    permissions: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    totp_secret: Mapped[str] = mapped_column(String(64), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    def effective_permissions(self) -> list[str]:
        if self.permissions is not None:
            return list(self.permissions)
        return list(ROLE_DEFAULT_PERMISSIONS.get(self.role, ROLE_DEFAULT_PERMISSIONS["AUDITOR"]))
