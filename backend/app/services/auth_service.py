"""Customer account creation, biometric login challenge, and profile service (DEC-020)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
from sqlalchemy import and_, select, update
from sqlalchemy.orm import Session

from ai.liveness.active_challenge import generate_challenge
from app.core.config import Settings, settings as default_settings
from app.core.errors import BackendError
from app.models.biometric_template import BiometricTemplate
from app.models.kyc_session import KYCSession
from app.models.login_verification import LoginVerification, LoginVerificationStatus
from app.models.user import User
from app.schemas.auth import (
    LoginChallengeResponse,
    LoginVideoUploadResponse,
    TokenResponse,
    UserProfileResponse,
)
from app.security.jwt import create_access_token
from app.services.audit_service import record_audit_event
from app.services.media_storage import ALLOWED_VIDEO_TYPES, StoredMedia, delete_media, resolve_storage_key
from app.services.step_up_service import get_active_template
from app.services.wallet_service import get_or_create_wallet

MAX_FAILED_BIOMETRIC_LOGINS = 3
_EMBEDDING_DIM = 128


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _normalize_email(raw: Any) -> Optional[str]:
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip().lower()
    return cleaned if "@" in cleaned and len(cleaned) >= 5 else None


def _normalize_name(raw: Any) -> Optional[str]:
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    return cleaned[:128] if cleaned else None


def create_account_for_onboarding(
    db: Session,
    session: KYCSession,
    personal_information: dict[str, Any],
    cfg: Settings = default_settings,
    *,
    kyc_badge: str = "APPROVED",
) -> tuple[User, str, int]:
    """Create a User + simulated DZD Wallet when an anonymous onboarding session submits."""
    email = _normalize_email(personal_information.get("email"))
    full_name = _normalize_name(
        personal_information.get("full_name")
        or personal_information.get("name")
        # The app sends first_name / last_name (lib/onboarding.dart).
        or " ".join(
            str(personal_information.get(k) or "").strip() for k in ("first_name", "last_name")
        ).strip()
        or None
    )
    phone_number = None
    raw_phone = personal_information.get("mobile") or personal_information.get("phone_number")
    if raw_phone:
        from app.services.transaction_service import normalize_phone

        phone_number = normalize_phone(str(raw_phone))
        if db.scalar(select(User.id).where(User.phone_number == phone_number)) is not None:
            raise BackendError("PHONE_ALREADY_REGISTERED", "An account with this mobile number already exists.", 409)
    if email is not None:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:
            raise BackendError("EMAIL_ALREADY_REGISTERED", "An account with this email already exists.", 409)

    now = _utcnow()
    user = User(
        id=f"usr_{uuid.uuid4().hex[:12]}",
        customer_number=f"BEA-{uuid.uuid4().hex[:8].upper()}",
        email=email,
        full_name=full_name,
        phone_number=phone_number,
        status="ACTIVE",
        kyc_badge=kyc_badge,
        failed_biometric_logins=0,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()

    # Re-bind session ownership to the newly created customer account & provision 10,000 DZD wallet
    session.owner_user_id = user.id
    get_or_create_wallet(db, owner_user_id=user.id, cfg=cfg)

    record_audit_event(
        db,
        session_id=session.id,
        event_type="CUSTOMER_ACCOUNT_CREATED",
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        details={"customer_number": user.customer_number, "has_email": email is not None},
    )
    token, expires_in = create_access_token(user.id, cfg=cfg)
    return user, token, expires_in


def _find_user_by_identifier(db: Session, identifier: str) -> Optional[User]:
    cleaned = identifier.strip()
    if "@" in cleaned:
        return db.scalar(select(User).where(User.email == cleaned.lower()))
    return db.scalar(select(User).where(User.customer_number == cleaned.upper()))


def issue_login_challenge(
    db: Session,
    identifier: str,
    cfg: Settings = default_settings,
) -> LoginChallengeResponse:
    """Issue a one-time head-turn challenge for biometric login (no app PIN)."""
    user = _find_user_by_identifier(db, identifier)
    if user is None:
        raise BackendError("USER_NOT_FOUND", "No customer account matches that identifier.", 404)

    if user.status != "ACTIVE" or user.failed_biometric_logins >= MAX_FAILED_BIOMETRIC_LOGINS:
        raise BackendError(
            "ACCOUNT_LOCKED_REVERIFY",
            "Biometric login is locked after 3 failed attempts. Please re-verify or contact your branch.",
            403,
        )

    template = get_active_template(db, user.id)
    if template is None:
        raise BackendError("BIOMETRIC_NOT_ENROLLED", "No active biometric template for this account.", 409)

    now = _utcnow()
    lv = LoginVerification(
        id=f"lver_{uuid.uuid4().hex}",
        user_id=user.id,
        template_id=template.id,
        steps=list(generate_challenge(cfg.liveness_challenge_length)),
        status=LoginVerificationStatus.ISSUED.value,
        issued_at=now,
        expires_at=now + timedelta(seconds=cfg.liveness_challenge_ttl_seconds),
    )
    db.add(lv)
    record_audit_event(
        db,
        session_id=None,
        event_type="BIOMETRIC_LOGIN_CHALLENGE_ISSUED",
        actor_user_id=user.id,
        resource_type="login_verification",
        resource_id=lv.id,
        details={"step_count": len(lv.steps)},
    )
    db.commit()
    return LoginChallengeResponse(
        login_verification_id=lv.id,
        steps=list(lv.steps),  # type: ignore[arg-type]
        issued_at=now,
        expires_at=lv.expires_at,
        max_video_bytes=cfg.max_liveness_video_bytes,
        accepted_content_types=sorted(ALLOWED_VIDEO_TYPES),
        attempts_remaining=max(0, MAX_FAILED_BIOMETRIC_LOGINS - user.failed_biometric_logins),
    )


def _get_login_verification_or_404(db: Session, login_verification_id: str) -> LoginVerification:
    lv = db.get(LoginVerification, login_verification_id)
    if lv is None:
        raise BackendError("LOGIN_VERIFICATION_NOT_FOUND", "Biometric login challenge not found.", 404)
    return lv


def assert_login_ready_for_upload(
    db: Session,
    login_verification_id: str,
    cfg: Settings = default_settings,
) -> LoginVerification:
    lv = _get_login_verification_or_404(db, login_verification_id)
    now = _utcnow()
    if lv.status == LoginVerificationStatus.EXPIRED.value or _ensure_utc(lv.expires_at) <= now:
        lv.status = LoginVerificationStatus.EXPIRED.value
        db.commit()
        raise BackendError("LOGIN_CHALLENGE_EXPIRED", "Biometric login challenge has expired.", 410)
    if lv.status != LoginVerificationStatus.ISSUED.value:
        raise BackendError(
            "LOGIN_CHALLENGE_NOT_READY",
            f"Cannot upload video in state '{lv.status}'.",
            409,
        )
    return lv


def attach_login_video(
    db: Session,
    login_verification_id: str,
    stored: StoredMedia,
    cfg: Settings = default_settings,
) -> LoginVideoUploadResponse:
    lv = _get_login_verification_or_404(db, login_verification_id)
    now = _utcnow()
    if _ensure_utc(lv.expires_at) <= now:
        delete_media(stored.path)
        lv.status = LoginVerificationStatus.EXPIRED.value
        db.commit()
        raise BackendError("LOGIN_CHALLENGE_EXPIRED", "Biometric login challenge has expired.", 410)

    claimed = db.execute(
        update(LoginVerification)
        .where(
            and_(
                LoginVerification.id == login_verification_id,
                LoginVerification.status == LoginVerificationStatus.ISSUED.value,
            )
        )
        .values(
            status=LoginVerificationStatus.MEDIA_UPLOADED.value,
            media_path=stored.storage_key,
            media_sha256=None,
            attempts=lv.attempts + 1,
        )
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        db.rollback()
        delete_media(stored.path)
        raise BackendError("LOGIN_CHALLENGE_NOT_READY", "Login challenge is no longer awaiting video.", 409)

    record_audit_event(
        db,
        session_id=None,
        event_type="BIOMETRIC_LOGIN_VIDEO_UPLOADED",
        actor_user_id=lv.user_id,
        resource_type="login_verification",
        resource_id=lv.id,
        details={"size_bytes": stored.size_bytes},
    )
    db.commit()
    return LoginVideoUploadResponse(
        login_verification_id=lv.id,
        status=LoginVerificationStatus.MEDIA_UPLOADED.value,
        media_sha256=stored.storage_key,
    )


def verify_login_challenge(
    db: Session,
    login_verification_id: str,
    adapter: Any,
    cfg: Settings = default_settings,
) -> TokenResponse:
    lv = _get_login_verification_or_404(db, login_verification_id)
    user = db.get(User, lv.user_id)
    if user is None:
        raise BackendError("USER_NOT_FOUND", "Account not found.", 404)

    if user.status != "ACTIVE" or user.failed_biometric_logins >= MAX_FAILED_BIOMETRIC_LOGINS:
        raise BackendError(
            "ACCOUNT_LOCKED_REVERIFY",
            "Biometric login is locked after 3 failed attempts. Please re-verify or contact your branch.",
            403,
        )

    now = _utcnow()
    if lv.status == LoginVerificationStatus.EXPIRED.value or _ensure_utc(lv.expires_at) <= now:
        if lv.media_path:
            delete_media(resolve_storage_key(cfg.biometric_storage_dir, lv.media_path))
        lv.status = LoginVerificationStatus.EXPIRED.value
        lv.media_path = None
        db.commit()
        raise BackendError("LOGIN_CHALLENGE_EXPIRED", "Biometric login challenge has expired.", 410)

    claimed = db.execute(
        update(LoginVerification)
        .where(
            and_(
                LoginVerification.id == login_verification_id,
                LoginVerification.status == LoginVerificationStatus.MEDIA_UPLOADED.value,
            )
        )
        .values(status=LoginVerificationStatus.VERIFYING.value)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise BackendError("LOGIN_CHALLENGE_NOT_READY", "Upload login video before verifying.", 409)
    db.commit()

    db.refresh(lv)
    template = db.get(BiometricTemplate, lv.template_id)
    if template is None or not template.active:
        if lv.media_path:
            delete_media(resolve_storage_key(cfg.biometric_storage_dir, lv.media_path))
        lv.status = LoginVerificationStatus.REJECTED.value
        lv.media_path = None
        db.commit()
        raise BackendError("BIOMETRIC_NOT_ENROLLED", "Enrolled biometric template is no longer active.", 409)

    assert lv.media_path is not None
    video_path = resolve_storage_key(cfg.biometric_storage_dir, lv.media_path)
    enrolled_vec = np.frombuffer(template.embedding, dtype=np.float32).copy()
    if enrolled_vec.shape != (_EMBEDDING_DIM,):
        delete_media(video_path)
        lv.status = LoginVerificationStatus.REJECTED.value
        lv.media_path = None
        db.commit()
        raise BackendError("TEMPLATE_CORRUPT", "Stored biometric template is invalid.", 500)

    try:
        outcome = adapter.verify_step_up(
            verification_id=lv.id,
            video_path=video_path,
            expected_sequence=list(lv.steps),
            template_embedding=enrolled_vec,
        )
    except Exception:
        lv.status = LoginVerificationStatus.REJECTED.value
        lv.media_path = None
        db.commit()
        raise
    finally:
        delete_media(video_path)

    lv.media_path = None
    lv.verified_at = _utcnow()
    lv.result = {
        "status": outcome.status,
        "reason": outcome.reason,
        "temporal_liveness": outcome.temporal_liveness.model_dump(mode="json"),
        "identity_match": outcome.identity_match.model_dump(mode="json"),
        "pipeline": outcome.pipeline_result,
    }

    if outcome.status == "APPROVED":
        lv.status = LoginVerificationStatus.CONSUMED.value
        lv.consumed_at = lv.verified_at
        user.failed_biometric_logins = 0
        token, expires_in = create_access_token(user.id, cfg=cfg)
        record_audit_event(
            db,
            session_id=None,
            event_type="BIOMETRIC_LOGIN_SUCCEEDED",
            actor_user_id=user.id,
            resource_type="login_verification",
            resource_id=lv.id,
            details={"reason": outcome.reason},
        )
        db.commit()
        return TokenResponse(
            access_token=token,
            expires_in=expires_in,
            user_id=user.id,
            customer_number=user.customer_number,
        )

    # Failed biometric login -> increment failure counter; lock at 3 attempts (DEC-020)
    lv.status = LoginVerificationStatus.REJECTED.value
    user.failed_biometric_logins += 1
    locked = user.failed_biometric_logins >= MAX_FAILED_BIOMETRIC_LOGINS
    if locked:
        user.status = "LOCKED"

    record_audit_event(
        db,
        session_id=None,
        event_type="BIOMETRIC_LOGIN_LOCKED" if locked else "BIOMETRIC_LOGIN_FAILED",
        actor_user_id=user.id,
        resource_type="login_verification",
        resource_id=lv.id,
        details={"reason": outcome.reason, "failed_count": user.failed_biometric_logins},
    )
    db.commit()

    if locked:
        raise BackendError(
            "ACCOUNT_LOCKED_REVERIFY",
            "Biometric login locked after 3 failed attempts. Please re-verify or contact your branch.",
            403,
        )
    remaining = MAX_FAILED_BIOMETRIC_LOGINS - user.failed_biometric_logins
    raise BackendError(
        outcome.reason or "BIOMETRIC_LOGIN_FAILED",
        f"Biometric login failed ({remaining} attempt(s) remaining).",
        401,
    )


def get_user_profile(db: Session, user_id: str) -> UserProfileResponse:
    user = db.get(User, user_id)
    if user is None:
        raise BackendError("USER_NOT_FOUND", "Customer account not found.", 404)
    return UserProfileResponse(
        user_id=user.id,
        customer_number=user.customer_number,
        email=user.email,
        full_name=user.full_name,
        status=user.status,
        kyc_badge=user.kyc_badge,
    )
