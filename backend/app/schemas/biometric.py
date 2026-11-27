"""Schemas for biometric enrollment status and payment step-up verification (DEC-017)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel

from app.schemas.kyc import ComponentCheckResult

_LIMITATIONS = (
    "Active head-turn challenge is weak liveness evidence. It is NOT presentation-attack detection "
    "and does not defeat high-quality replays, masks, deepfakes, or camera injection."
)


class EnrollmentStatusResponse(BaseModel):
    enrolled: bool
    enrolled_at: Optional[datetime] = None
    model: Optional[str] = None


class PaymentVerificationChallengeResponse(BaseModel):
    """Server-issued step-up challenge. Step semantics match LivenessChallengeResponse."""

    verification_id: str
    steps: list[Literal["LEFT", "RIGHT", "CENTER"]]
    issued_at: datetime
    expires_at: datetime
    amount: str
    currency: str
    recipient_reference: str
    max_video_bytes: int
    accepted_content_types: list[str]
    liveness_method: Literal["ACTIVE_CHALLENGE"] = "ACTIVE_CHALLENGE"
    limitations: str = _LIMITATIONS


class PaymentVerificationResultResponse(BaseModel):
    verification_id: str
    status: Literal["APPROVED", "REJECTED", "RETRY"]
    reason: str
    temporal_liveness: ComponentCheckResult
    identity_match: ComponentCheckResult
    passive_anti_spoofing: ComponentCheckResult
    executed_at: datetime
    valid_until: Optional[datetime] = None
