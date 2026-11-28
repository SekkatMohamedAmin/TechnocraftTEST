"""Staff-visible biometric evidence, encrypted at rest (DEC-026).

Raw uploads are still deleted after the AI decision. Before deletion, a reduced copy is kept for staff
review: ID document images (re-encoded JPEG, metadata stripped) and a few frames from each liveness or
payment step-up video. Files are Fernet-encrypted; rows expire after `evidence_retention_days`.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BiometricEvidence(Base):
    __tablename__ = "biometric_evidence"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    subject_type: Mapped[str] = mapped_column(String(32), nullable=False)  # kyc_session | payment_verification
    subject_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)  # ID_FRONT | ID_BACK | LIVE_FRAME | STEP_UP_FRAME
    index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    storage_key: Mapped[str] = mapped_column(String(160), nullable=False)
    content_type: Mapped[str] = mapped_column(String(32), nullable=False, default="image/jpeg")
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
