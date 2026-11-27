"""Payment step-up biometric verification bound to one payment intent (DEC-017)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PaymentVerificationStatus(str, Enum):
    ISSUED = "ISSUED"
    VERIFYING = "VERIFYING"  # transient: video claimed atomically, AI running
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    RETRY = "RETRY"  # unusable evidence; client must create a new verification


class PaymentVerification(Base):
    __tablename__ = "payment_verifications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    template_id: Mapped[str] = mapped_column(String(64), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    recipient_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    steps: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=PaymentVerificationStatus.ISSUED.value)
    result: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_by_payment_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
