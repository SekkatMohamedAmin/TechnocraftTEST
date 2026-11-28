"""Biometric enrollment status and payment step-up verification (DEC-017).

Each payment intent (amount, currency, recipient) gets its own server-random head-turn
challenge. The uploaded video is checked for the challenge and a frontal frame is matched
against the user's enrolled template. The approved verification can authorise exactly that
payment once, within the freshness window. All decisions are made here, never by the client.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import numpy as np
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ai.liveness.active_challenge import generate_challenge
from app.core.config import Settings, settings as default_settings
from app.core.errors import BackendError, ForbiddenError
from app.models.biometric_template import BiometricTemplate
from app.models.payment_verification import PaymentVerification, PaymentVerificationStatus
from app.schemas.biometric import (
    EnrollmentStatusResponse,
    PaymentVerificationChallengeResponse,
    PaymentVerificationResultResponse,
)
from app.schemas.kyc import ComponentCheckResult
from app.schemas.wallet import PaymentVerificationCreateRequest
from app.services.audit_service import record_audit_event
from app.services.media_storage import ALLOWED_VIDEO_TYPES, StoredMedia, delete_media

STEP_UP_ID_PREFIX = "pver_"
_EMBEDDING_DIM = 128


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _passive_unavailable() -> ComponentCheckResult:
    return ComponentCheckResult(
        status="UNAVAILABLE",
        measurable=False,
        score=None,
        detail="Passive anti-spoofing model unavailable (demo-licence MiniFASNet, DEC-018; not validated).",
    )


def get_active_template(db: Session, user_id: str) -> Optional[BiometricTemplate]:
    return db.scalar(
        select(BiometricTemplate)
        .where(BiometricTemplate.owner_user_id == user_id, BiometricTemplate.active.is_(True))
        .order_by(BiometricTemplate.created_at.desc())
        .limit(1)
    )


def get_enrollment_status(db: Session, user_id: str) -> EnrollmentStatusResponse:
    template = get_active_template(db, user_id)
    if template is None:
        return EnrollmentStatusResponse(enrolled=False)
    return EnrollmentStatusResponse(
        enrolled=True, enrolled_at=_ensure_utc(template.created_at), model=template.model
    )


def create_verification(
    db: Session,
    actor_user_id: str,
    payload: PaymentVerificationCreateRequest,
    cfg: Settings = default_settings,
) -> PaymentVerificationChallengeResponse:
    if payload.currency != cfg.supported_currency:
        raise BackendError("UNSUPPORTED_CURRENCY", f"Currency '{payload.currency}' is not supported.", 422)
    template = get_active_template(db, actor_user_id)
    if template is None:
        raise BackendError(
            "BIOMETRIC_NOT_ENROLLED", "Complete account opening (biometric enrollment) before paying.", 409
        )
    now = _utcnow()
    verification = PaymentVerification(
        id=f"{STEP_UP_ID_PREFIX}{uuid.uuid4().hex}",
        owner_user_id=actor_user_id,
        template_id=template.id,
        amount=payload.amount,
        currency=payload.currency,
        recipient_reference=payload.recipient_reference,
        steps=list(generate_challenge(cfg.liveness_challenge_length)),
        status=PaymentVerificationStatus.ISSUED.value,
        issued_at=now,
        expires_at=now + timedelta(seconds=cfg.liveness_challenge_ttl_seconds),
    )
    db.add(verification)
    record_audit_event(
        db,
        session_id=None,
        event_type="PAYMENT_STEP_UP_ISSUED",
        actor_user_id=actor_user_id,
        resource_type="payment_verification",
        resource_id=verification.id,
        details={"amount": f"{payload.amount:.2f}", "currency": payload.currency, "step_count": len(verification.steps)},
    )
    db.commit()
    return PaymentVerificationChallengeResponse(
        verification_id=verification.id,
        steps=list(verification.steps),  # type: ignore[arg-type]
        issued_at=now,
        expires_at=verification.expires_at,
        amount=f"{payload.amount:.2f}",
        currency=payload.currency,
        recipient_reference=payload.recipient_reference,
        max_video_bytes=cfg.max_liveness_video_bytes,
        accepted_content_types=sorted(ALLOWED_VIDEO_TYPES),
    )


def _get_owned_verification(db: Session, verification_id: str, actor_user_id: str) -> PaymentVerification:
    verification = db.get(PaymentVerification, verification_id)
    if verification is None:
        raise BackendError("VERIFICATION_NOT_FOUND", "Payment verification not found.", 404)
    if verification.owner_user_id != actor_user_id:
        record_audit_event(
            db,
            session_id=None,
            event_type="UNAUTHORIZED_ACCESS_ATTEMPT",
            actor_user_id=actor_user_id,
            resource_type="payment_verification",
            resource_id=verification_id,
        )
        db.commit()
        raise ForbiddenError("Access to this payment verification is forbidden.")
    return verification


def _require_uploadable(verification: PaymentVerification) -> None:
    if verification.status != PaymentVerificationStatus.ISSUED.value:
        raise BackendError("VERIFICATION_ALREADY_USED", "This payment verification has already been answered.", 409)
    if _ensure_utc(verification.expires_at) <= _utcnow():
        raise BackendError("VERIFICATION_EXPIRED", "Payment verification expired; start a new one.", 409)


def check_video_upload_allowed(db: Session, verification_id: str, actor_user_id: str) -> None:
    """Pre-flight ownership/state check BEFORE any upload bytes are stored."""
    _require_uploadable(_get_owned_verification(db, verification_id, actor_user_id))


def run_verification(
    db: Session,
    verification_id: str,
    actor_user_id: str,
    media: StoredMedia,
    adapter: object,
    cfg: Settings = default_settings,
) -> PaymentVerificationResultResponse:
    """Claim the verification atomically, evaluate the video, record the result, delete the video."""
    try:
        verification = _get_owned_verification(db, verification_id, actor_user_id)
        _require_uploadable(verification)
        template = db.get(BiometricTemplate, verification.template_id)
        if template is None or not template.active:
            raise BackendError("BIOMETRIC_NOT_ENROLLED", "The enrolled template is no longer active.", 409)
        verify_fn = getattr(adapter, "verify_step_up", None)
        if verify_fn is None:
            raise BackendError("STEP_UP_UNSUPPORTED", "Configured verifier cannot run payment step-up.", 500)
        embedding = np.frombuffer(template.embedding, dtype=np.float32)
        if embedding.size != _EMBEDDING_DIM:
            raise BackendError("BIOMETRIC_TEMPLATE_INVALID", "Enrolled template is invalid.", 500)
        claimed = db.execute(
            update(PaymentVerification)
            .where(
                PaymentVerification.id == verification.id,
                PaymentVerification.status == PaymentVerificationStatus.ISSUED.value,
            )
            .values(status=PaymentVerificationStatus.VERIFYING.value)
            .execution_options(synchronize_session=False)
        ).rowcount
        if claimed != 1:
            db.rollback()
            raise BackendError("VERIFICATION_ALREADY_USED", "This payment verification has already been answered.", 409)
        # DEC-026: one encrypted frame of the step-up video for staff transaction review (committed with the result).
        from app.services.evidence_service import capture_video_frames

        capture_video_frames(db, subject_type="payment_verification", subject_id=verification.id,
                             kind="STEP_UP_FRAME", video_path=media.path, count=1, cfg=cfg)
        db.commit()  # release the write lock while CPU-bound inference runs

        try:
            outcome = verify_fn(
                verification_id=verification.id,
                video_path=media.path,
                expected_sequence=list(verification.steps),
                template_embedding=embedding,
            )
        except BaseException:
            verification.status = PaymentVerificationStatus.RETRY.value
            verification.executed_at = _utcnow()
            verification.result = {"reason": "AI_PROCESSING_ERROR"}
            db.commit()
            raise
    finally:
        delete_media(media.path)

    verification.status = outcome.status
    verification.executed_at = outcome.executed_at
    passive = outcome.passive_anti_spoofing or _passive_unavailable()
    verification.result = {
        "reason": outcome.reason,
        "temporal_liveness": outcome.temporal_liveness.model_dump(mode="json"),
        "identity_match": outcome.identity_match.model_dump(mode="json"),
        "passive_anti_spoofing": passive.model_dump(mode="json"),
        "pipeline": outcome.pipeline_result,  # server-only: scores + stages for staff review
    }
    record_audit_event(
        db,
        session_id=None,
        event_type="PAYMENT_STEP_UP_EVALUATED",
        actor_user_id=actor_user_id,
        resource_type="payment_verification",
        resource_id=verification.id,
        details={"status": outcome.status, "reason": outcome.reason, "ai_latency_ms": outcome.latency_ms},
    )
    db.commit()
    valid_until = (
        _ensure_utc(outcome.executed_at) + timedelta(minutes=cfg.payment_verification_max_age_minutes)
        if outcome.status == PaymentVerificationStatus.APPROVED.value
        else None
    )
    return PaymentVerificationResultResponse(
        verification_id=verification.id,
        status=outcome.status,  # type: ignore[arg-type]
        reason=outcome.reason,
        temporal_liveness=outcome.temporal_liveness,
        identity_match=outcome.identity_match,
        passive_anti_spoofing=passive,
        executed_at=outcome.executed_at,
        valid_until=valid_until,
    )
