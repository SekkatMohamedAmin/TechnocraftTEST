"""Biometric login challenge verification ORM model (DEC-020)."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class LoginVerificationStatus(str, Enum):
    ISSUED = "ISSUED"
    MEDIA_UPLOADED = "MEDIA_UPLOADED"
    VERIFYING = "VERIFYING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    RETRY = "RETRY"
    CONSUMED = "CONSUMED"
    EXPIRED = "EXPIRED"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class LoginVerification(Base):
    """Server-issued active head-turn challenge for biometric login (no app PIN)."""

    __tablename__ = "login_verifications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    template_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("biometric_templates.id"), nullable=False
    )
    steps: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=LoginVerificationStatus.ISSUED.value)
    media_path: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    media_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    result: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
