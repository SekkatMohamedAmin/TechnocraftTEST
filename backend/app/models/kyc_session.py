"""KYC session ORM model with server-authoritative state."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class KYCState(str, Enum):
    CREATED = "CREATED"
    DOCUMENTS_SUBMITTED = "DOCUMENTS_SUBMITTED"
    BIOMETRIC_PENDING = "BIOMETRIC_PENDING"
    VERIFYING = "VERIFYING"  # transient: verification claimed atomically, AI running
    BIOMETRIC_APPROVED = "BIOMETRIC_APPROVED"
    BIOMETRIC_REJECTED = "BIOMETRIC_REJECTED"
    MANUAL_REVIEW = "MANUAL_REVIEW"
    SUBMITTED = "SUBMITTED"
    EXPIRED = "EXPIRED"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class KYCSession(Base):
    """Persistent KYC onboarding session."""

    __tablename__ = "kyc_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    applicant_ref: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default=KYCState.CREATED.value)
    document_metadata: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    capture_metadata: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    verification_result: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # Server-only liveness challenge state (steps, expiry, attempts, private storage key). Never returned to clients.
    liveness_challenge: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # Server-only uploaded ID document image keys per side (DEC-017). Never returned to clients.
    document_media: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # Server-only embedding captured at approval, persisted as a template on dossier submission.
    enrollment_embedding: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    # Server-only full verification record (scores + pipeline stages) for staff review (DEC-019).
    pipeline_result: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    dossier_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    payment_consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_consumed_by_payment_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reviewed_by_staff_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    review_decision_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
