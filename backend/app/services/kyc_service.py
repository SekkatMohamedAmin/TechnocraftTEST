"""Server-authoritative KYC session state machine, ownership, and business logic."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import update
from sqlalchemy.orm import Session, object_session

from ai.liveness.active_challenge import generate_challenge
from ai.ocr.tesseract_mrz import extract_mrz_from_image
from app.ai.verification_adapter import VerificationAdapter
from app.core.config import Settings, settings as default_settings
from app.core.errors import (
    ForbiddenError,
    InvalidTransitionError,
    LivenessChallengeError,
    MediaValidationError,
    SessionExpiredError,
    SessionNotFoundError,
)
from app.models.biometric_template import BiometricTemplate
from app.models.kyc_session import KYCSession, KYCState
from app.schemas.kyc import (
    CreateSessionRequest,
    KYCSessionResponse,
    LivenessChallengeResponse,
    SubmitCapturesRequest,
    SubmitDocumentsRequest,
    SubmitDossierRequest,
    SubmitDossierResponse,
    VerificationOutcomeResponse,
)
from app.services.audit_service import record_audit_event
from app.services.media_storage import (
    ALLOWED_VIDEO_TYPES,
    StoredMedia,
    delete_media,
    resolve_storage_key,
)

ACTIVE_CHALLENGE_CAPTURE_MODE = "active_challenge_video"
BIOMETRIC_TEMPLATE_MODEL = "sface_2021dec"
DOCUMENT_REQUIRED_SIDES: dict[str, tuple[str, ...]] = {
    "national_id": ("front", "back"),
    "passport": ("front",),
}

PERMITTED_ACTIONS: dict[str, list[str]] = {
    KYCState.CREATED.value: ["submit_documents", "upload_document_image"],
    KYCState.DOCUMENTS_SUBMITTED.value: ["submit_captures", "issue_liveness_challenge", "upload_liveness_video"],
    KYCState.BIOMETRIC_PENDING.value: ["verify_biometrics"],
    KYCState.VERIFYING.value: [],
    KYCState.BIOMETRIC_APPROVED.value: ["submit_dossier"],
    KYCState.BIOMETRIC_REJECTED.value: [],
    KYCState.MANUAL_REVIEW.value: ["submit_dossier"],
    KYCState.SUBMITTED.value: [],
    KYCState.EXPIRED.value: [],
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _strip_scores(record: dict) -> dict:
    """Remove numeric scores from every component of a verification record."""
    cleaned = dict(record)
    for key, value in record.items():
        if isinstance(value, dict) and "score" in value:
            cleaned[key] = {**value, "score": None}
    return cleaned


def _to_response(session: KYCSession) -> KYCSessionResponse:
    return KYCSessionResponse(
        session_id=session.id,
        owner_user_id=session.owner_user_id,
        state=session.state,
        applicant_ref=session.applicant_ref,
        created_at=_ensure_utc(session.created_at),
        updated_at=_ensure_utc(session.updated_at),
        expires_at=_ensure_utc(session.expires_at),
        permitted_next_actions=PERMITTED_ACTIONS.get(session.state, []),
        document_metadata=session.document_metadata,
        capture_metadata=session.capture_metadata,
        verification_result=_strip_scores(session.verification_result) if session.verification_result else None,
        dossier_id=session.dossier_id,
    )


def _purge_liveness_media(session: KYCSession, cfg: Settings) -> None:
    """Delete any stored liveness video and clear its key (privacy: no raw media retention)."""
    ch = session.liveness_challenge
    if not isinstance(ch, dict) or not ch.get("storage_key"):
        return
    video = resolve_storage_key(cfg.biometric_storage_dir, str(ch["storage_key"]))
    _capture_live_frames(session, video, cfg)
    delete_media(video)
    session.liveness_challenge = {**ch, "storage_key": None, "media_purged_at": _utcnow().isoformat()}


def _purge_document_media(session: KYCSession, cfg: Settings) -> None:
    """Delete uploaded ID document images (privacy: no raw media retention after a final decision)."""
    media = session.document_media
    if not isinstance(media, dict) or not media.get("sides"):
        return
    db = object_session(session)
    if db is not None:
        # DEC-026: keep an encrypted, reduced copy for staff review before the uploads are deleted.
        from app.services.evidence_service import capture_document_images

        sides = {
            side: resolve_storage_key(cfg.biometric_storage_dir, str(key))
            for side, key in dict(media.get("sides") or {}).items()
            if key
        }
        capture_document_images(db, session.id, sides, cfg)
    for key in dict(media.get("sides") or {}).values():
        if key:
            delete_media(resolve_storage_key(cfg.biometric_storage_dir, str(key)))
    session.document_media = {**media, "sides": {}, "media_purged_at": _utcnow().isoformat()}


def _capture_live_frames(session: KYCSession, video_path, cfg: Settings) -> None:
    """DEC-026: keep a few encrypted frames of the liveness video for staff review before deleting it."""
    db = object_session(session)
    if db is None:
        return
    from app.services.evidence_service import LIVE_FRAMES, capture_video_frames

    capture_video_frames(db, subject_type="kyc_session", subject_id=session.id, kind="LIVE_FRAME",
                         video_path=video_path, count=LIVE_FRAMES, cfg=cfg)


def purge_session_biometrics(session: KYCSession, cfg: Settings = default_settings) -> None:
    """Delete a session's liveness/document media and its enrollment template (caller commits)."""
    _purge_liveness_media(session, cfg)
    _purge_document_media(session, cfg)
    session.enrollment_embedding = None


def _is_expired(session: KYCSession, cfg: Settings) -> bool:
    """Onboarding TTL, except for states that wait on a human or are already final (review H1)."""
    now = _utcnow()
    if session.state == KYCState.SUBMITTED.value:
        return False
    if session.state == KYCState.MANUAL_REVIEW.value:
        held_since = _ensure_utc(session.updated_at)
        return held_since + timedelta(days=cfg.manual_review_retention_days) <= now
    return _ensure_utc(session.expires_at) <= now


def _get_owned_session(
    db: Session,
    session_id: str,
    actor_user_id: str,
    raise_on_expired: bool = True,
    cfg: Settings = default_settings,
) -> KYCSession:
    session = db.get(KYCSession, session_id)
    if session is None:
        raise SessionNotFoundError(session_id)

    if session.owner_user_id != actor_user_id:
        record_audit_event(
            db,
            session.id,
            "UNAUTHORIZED_ACCESS_ATTEMPT",
            from_state=session.state,
            details={"actor_user_id": actor_user_id},
        )
        db.commit()
        raise ForbiddenError()

    if session.state == KYCState.EXPIRED.value:
        if raise_on_expired:
            raise SessionExpiredError(session_id)
        return session

    if _is_expired(session, cfg):
        prev = session.state
        session.state = KYCState.EXPIRED.value
        purge_session_biometrics(session, cfg)
        record_audit_event(db, session.id, "SESSION_EXPIRED", from_state=prev, to_state=session.state)
        db.commit()
        db.refresh(session)
        if raise_on_expired:
            raise SessionExpiredError(session_id)

    return session


def create_session(
    db: Session,
    payload: CreateSessionRequest,
    owner_user_id: str,
    cfg: Settings = default_settings,
) -> KYCSessionResponse:
    now = _utcnow()
    session = KYCSession(
        id=f"kyc_sess_{uuid.uuid4().hex[:12]}",
        owner_user_id=owner_user_id,
        applicant_ref=payload.applicant_ref,  # Non-authoritative metadata only
        state=KYCState.CREATED.value,
        created_at=now,
        updated_at=now,
        expires_at=now + timedelta(minutes=cfg.kyc_session_ttl_minutes),
    )
    db.add(session)
    db.flush()
    record_audit_event(
        db,
        session.id,
        "SESSION_CREATED",
        from_state=None,
        to_state=session.state,
        details={"owner_user_id": owner_user_id, "applicant_ref": payload.applicant_ref},
    )
    db.commit()
    db.refresh(session)
    return _to_response(session)


def get_session(
    db: Session, session_id: str, actor_user_id: str, cfg: Settings = default_settings
) -> KYCSessionResponse:
    session = _get_owned_session(db, session_id, actor_user_id, raise_on_expired=False, cfg=cfg)
    return _to_response(session)


def submit_documents(
    db: Session,
    session_id: str,
    actor_user_id: str,
    payload: SubmitDocumentsRequest,
    cfg: Settings = default_settings,
) -> KYCSessionResponse:
    session = _get_owned_session(db, session_id, actor_user_id, cfg=cfg)
    if session.state != KYCState.CREATED.value:
        record_audit_event(
            db,
            session.id,
            "TRANSITION_REJECTED",
            from_state=session.state,
            details={"action": "submit_documents", "actor_user_id": actor_user_id},
        )
        db.commit()
        raise InvalidTransitionError(session.state, "submit_documents")

    prev = session.state
    session.document_metadata = {
        "document_type": payload.document_type,
        "document_country": payload.document_country,
        "front_fixture_ref": payload.front_fixture_ref,
        "back_fixture_ref": payload.back_fixture_ref,
        "recorded_at": _utcnow().isoformat(),
    }
    session.state = KYCState.DOCUMENTS_SUBMITTED.value
    record_audit_event(
        db,
        session.id,
        "DOCUMENTS_SUBMITTED",
        from_state=prev,
        to_state=session.state,
        details={"document_type": payload.document_type, "actor_user_id": actor_user_id},
    )
    db.commit()
    db.refresh(session)
    return _to_response(session)


def submit_captures(
    db: Session,
    session_id: str,
    actor_user_id: str,
    payload: SubmitCapturesRequest,
    cfg: Settings = default_settings,
) -> KYCSessionResponse:
    session = _get_owned_session(db, session_id, actor_user_id, cfg=cfg)
    if session.state != KYCState.DOCUMENTS_SUBMITTED.value:
        record_audit_event(
            db,
            session.id,
            "TRANSITION_REJECTED",
            from_state=session.state,
            details={"action": "submit_captures", "actor_user_id": actor_user_id},
        )
        db.commit()
        raise InvalidTransitionError(session.state, "submit_captures")

    prev = session.state
    # Capture metadata records presence only; it NEVER proves liveness.
    session.capture_metadata = {
        "selfie_with_id_ref": payload.selfie_with_id_ref,
        "live_video_ref": payload.live_video_ref,
        "video_duration_seconds": payload.video_duration_seconds,
        "capture_source": payload.capture_source,
        "liveness_verified": False,
        "recorded_at": _utcnow().isoformat(),
    }
    session.state = KYCState.BIOMETRIC_PENDING.value
    record_audit_event(
        db,
        session.id,
        "CAPTURES_SUBMITTED",
        from_state=prev,
        to_state=session.state,
        details={
            "capture_source": payload.capture_source,
            "video_duration_seconds": payload.video_duration_seconds,
            "actor_user_id": actor_user_id,
        },
    )
    db.commit()
    db.refresh(session)
    return _to_response(session)


def verify_biometrics(
    db: Session,
    session_id: str,
    actor_user_id: str,
    adapter: VerificationAdapter,
    cfg: Settings = default_settings,
) -> KYCSessionResponse:
    session = _get_owned_session(db, session_id, actor_user_id, cfg=cfg)
    if session.state != KYCState.BIOMETRIC_PENDING.value:
        record_audit_event(
            db,
            session.id,
            "TRANSITION_REJECTED",
            from_state=session.state,
            details={"action": "verify_biometrics", "actor_user_id": actor_user_id},
        )
        db.commit()
        raise InvalidTransitionError(session.state, "verify_biometrics")

    # Atomically claim the session so concurrent verify calls cannot both process the same evidence.
    claimed = db.execute(
        update(KYCSession)
        .where(KYCSession.id == session.id, KYCSession.state == KYCState.BIOMETRIC_PENDING.value)
        .values(state=KYCState.VERIFYING.value, updated_at=_utcnow())
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        db.rollback()
        raise InvalidTransitionError(
            KYCState.VERIFYING.value, "verify_biometrics", detail="Verification already in progress or completed."
        )
    db.commit()  # release the write lock while CPU-bound inference runs
    session.state = KYCState.VERIFYING.value

    capture_metadata = session.capture_metadata or {}
    is_active_challenge = capture_metadata.get("capture_mode") == ACTIVE_CHALLENGE_CAPTURE_MODE
    attempts_used = int((session.liveness_challenge or {}).get("attempts", 0)) if is_active_challenge else 0
    try:
        if is_active_challenge:
            outcome = _run_active_challenge_verification(session, adapter, cfg)
        else:
            outcome = adapter.verify_session(
                session_id=session.id,
                document_metadata=session.document_metadata or {},
                capture_metadata=capture_metadata,
            )
    except BaseException:
        # Never leave a session stuck in VERIFYING. Challenge media is already deleted, so a
        # challenge session goes back to DOCUMENTS_SUBMITTED (or MANUAL_REVIEW when out of attempts).
        if not is_active_challenge:
            session.state = KYCState.BIOMETRIC_PENDING.value
        elif attempts_used < cfg.liveness_max_attempts:
            session.state = KYCState.DOCUMENTS_SUBMITTED.value
        else:
            session.state = KYCState.MANUAL_REVIEW.value
        if session.state == KYCState.MANUAL_REVIEW.value:
            _purge_document_media(session, cfg)
        session.updated_at = _utcnow()
        record_audit_event(
            db,
            session.id,
            "BIOMETRIC_VERIFICATION_ERROR",
            from_state=KYCState.VERIFYING.value,
            to_state=session.state,
            details={"actor_user_id": actor_user_id},
        )
        db.commit()
        raise

    prev = KYCState.BIOMETRIC_PENDING.value
    if outcome.overall_status == "APPROVED":
        next_state = KYCState.BIOMETRIC_APPROVED.value
    elif outcome.overall_status == "REJECTED":
        next_state = (
            KYCState.MANUAL_REVIEW.value
            if cfg.route_rejections_to_manual_review
            else KYCState.BIOMETRIC_REJECTED.value
        )
    elif (
        is_active_challenge
        and outcome.overall_status in ("INSUFFICIENT_EVIDENCE", "PROCESSING_ERROR")
        and attempts_used < cfg.liveness_max_attempts
    ):
        # Retryable capture problem (e.g. too short, poor quality): the client may request a new challenge.
        next_state = KYCState.DOCUMENTS_SUBMITTED.value
    else:
        next_state = KYCState.MANUAL_REVIEW.value

    full = outcome.model_dump(mode="json")
    # Server-only: full record with scores (+ pipeline stages when available) for staff review.
    session.pipeline_result = outcome.pipeline_result or {"legacy_outcome": full}
    # Client-visible record: scores stripped (security decision DEC-019; scores are admin-only).
    session.verification_result = _strip_scores(full)
    session.state = next_state
    session.updated_at = _utcnow()
    if (
        next_state in (KYCState.BIOMETRIC_APPROVED.value, KYCState.MANUAL_REVIEW.value)
        and outcome.enrollment_embedding
    ):
        session.enrollment_embedding = outcome.enrollment_embedding
    if next_state != KYCState.DOCUMENTS_SUBMITTED.value:
        _purge_document_media(session, cfg)
    if "DEMO_BYPASS" in str(session.pipeline_result):
        # DEC-027: the head-turn check failed and the dev/demo fallback let onboarding continue.
        record_audit_event(db, session.id, "LIVENESS_DEMO_BYPASS_USED", from_state=prev, to_state=next_state,
                           details={"verification_id": outcome.verification_id, "actor_user_id": actor_user_id})
    record_audit_event(
        db,
        session.id,
        "BIOMETRIC_VERIFICATION_RUN",
        from_state=prev,
        to_state=next_state,
        details={
            "verification_id": outcome.verification_id,
            "overall_status": outcome.overall_status,
            "reason": outcome.reason,
            "actor_user_id": actor_user_id,
        },
    )
    db.commit()
    db.refresh(session)
    return _to_response(session)


def submit_dossier(
    db: Session,
    session_id: str,
    actor_user_id: str,
    payload: SubmitDossierRequest,
    cfg: Settings = default_settings,
) -> SubmitDossierResponse:
    session = _get_owned_session(db, session_id, actor_user_id, cfg=cfg)
    # A dossier needs a face verification. DEC-027 exception: with the dev/demo switch BEA_DEMO_LIVENESS_BYPASS
    # on, the app may skip the face-check page and submit from DOCUMENTS_SUBMITTED; the account then opens as
    # PENDING_REVIEW with no face template (no AI login, no payments) and the skip is audited.
    allowed = [KYCState.BIOMETRIC_APPROVED.value, KYCState.MANUAL_REVIEW.value]
    if cfg.demo_liveness_bypass:
        allowed.append(KYCState.DOCUMENTS_SUBMITTED.value)
    if session.state not in allowed:
        detail = "Biometric verification approval is required before dossier submission."
        record_audit_event(
            db,
            session.id,
            "TRANSITION_REJECTED",
            from_state=session.state,
            details={"action": "submit_dossier", "reason": detail, "actor_user_id": actor_user_id},
        )
        db.commit()
        raise InvalidTransitionError(session.state, "submit_dossier", detail=detail)

    prev = session.state
    is_manual_review = prev == KYCState.MANUAL_REVIEW.value
    skipped_face_check = prev == KYCState.DOCUMENTS_SUBMITTED.value
    if skipped_face_check:
        record_audit_event(db, session.id, "DOSSIER_SUBMITTED_WITHOUT_FACE_CHECK_DEMO", from_state=prev,
                           details={"actor_user_id": actor_user_id, "switch": "BEA_DEMO_LIVENESS_BYPASS"})
    now = _utcnow()
    dossier_id = f"kyc_dos_{uuid.uuid4().hex[:12]}"
    session.dossier_id = dossier_id
    if not is_manual_review:
        session.state = KYCState.SUBMITTED.value

    effective_user_id = actor_user_id
    customer_number: Optional[str] = None
    access_token: Optional[str] = None
    expires_in: Optional[int] = None
    if actor_user_id.startswith("onb_"):
        from app.services.auth_service import create_account_for_onboarding

        user, access_token, expires_in = create_account_for_onboarding(
            db,
            session,
            payload.personal_information,
            cfg=cfg,
            kyc_badge="PENDING_REVIEW" if (is_manual_review or skipped_face_check) else "APPROVED",
        )
        effective_user_id = user.id
        customer_number = user.customer_number

    enrolled = False
    if session.enrollment_embedding:
        db.execute(
            update(BiometricTemplate)
            .where(BiometricTemplate.owner_user_id == effective_user_id, BiometricTemplate.active.is_(True))
            .values(active=False, revoked_at=now)
            .execution_options(synchronize_session=False)
        )
        template_id = f"btpl_{uuid.uuid4().hex[:12]}"
        db.add(
            BiometricTemplate(
                id=template_id,
                owner_user_id=effective_user_id,
                embedding=session.enrollment_embedding,
                model=BIOMETRIC_TEMPLATE_MODEL,
                source_session_id=session.id,
                active=True,
                created_at=now,
            )
        )
        session.enrollment_embedding = None
        enrolled = True
        record_audit_event(
            db,
            session.id,
            "BIOMETRIC_TEMPLATE_ENROLLED",
            actor_user_id=effective_user_id,
            resource_type="biometric_template",
            resource_id=template_id,
            details={"model": BIOMETRIC_TEMPLATE_MODEL},
        )
    record_audit_event(
        db,
        session.id,
        "DOSSIER_SUBMITTED",
        from_state=prev,
        to_state=session.state,
        details={
            "dossier_id": dossier_id,
            "personal_info_keys": sorted(payload.personal_information.keys()),
            "actor_user_id": effective_user_id,
        },
    )
    db.commit()
    return SubmitDossierResponse(
        session_id=session.id,
        dossier_id=dossier_id,
        state=session.state,
        submitted_at=now,
        biometric_enrolled=enrolled,
        user_id=effective_user_id if customer_number is not None else None,
        customer_number=customer_number,
        access_token=access_token,
        expires_in=expires_in,
    )


def _run_active_challenge_verification(
    session: KYCSession,
    adapter: VerificationAdapter,
    cfg: Settings,
) -> VerificationOutcomeResponse:
    """Run the bound document + challenge-video verification, then delete the video."""
    ch = session.liveness_challenge
    if not isinstance(ch, dict) or ch.get("status") != "VIDEO_RECEIVED" or not ch.get("storage_key"):
        raise LivenessChallengeError("LIVENESS_VIDEO_MISSING", "No liveness video is bound to this session.")
    verify_fn = getattr(adapter, "verify_active_challenge_session", None)
    if verify_fn is None:
        raise LivenessChallengeError(
            "LIVENESS_VERIFICATION_UNSUPPORTED", "Configured verifier cannot evaluate liveness challenges.", 500
        )
    video_path = resolve_storage_key(cfg.biometric_storage_dir, str(ch["storage_key"]))
    kwargs: dict = {}
    if (session.document_metadata or {}).get("source") == "upload":
        front_key = ((session.document_media or {}).get("sides") or {}).get("front")
        if not front_key:
            delete_media(video_path)
            raise LivenessChallengeError("DOCUMENT_IMAGE_MISSING", "The uploaded ID document image is no longer available.")
        kwargs["document_path"] = resolve_storage_key(cfg.biometric_storage_dir, str(front_key))
    try:
        outcome: VerificationOutcomeResponse = verify_fn(
            session_id=session.id,
            document_metadata=session.document_metadata or {},
            video_path=video_path,
            expected_sequence=list(ch.get("steps") or []),
            **kwargs,
        )
    finally:
        _capture_live_frames(session, video_path, cfg)
        delete_media(video_path)
        session.liveness_challenge = {
            **ch,
            "status": "EVALUATED",
            "storage_key": None,
            "media_purged_at": _utcnow().isoformat(),
        }
    return outcome


def _challenge_expires_at(ch: dict) -> datetime:
    return _ensure_utc(datetime.fromisoformat(str(ch["expires_at"])))


def issue_liveness_challenge(
    db: Session,
    session_id: str,
    actor_user_id: str,
    cfg: Settings = default_settings,
    applicant_ref: Optional[str] = None,
) -> LivenessChallengeResponse:
    """Issue a fresh server-random head-turn challenge for the session's liveness video."""
    session = _get_owned_session(db, session_id, actor_user_id, cfg=cfg)
    if session.state != KYCState.DOCUMENTS_SUBMITTED.value:
        record_audit_event(
            db,
            session.id,
            "TRANSITION_REJECTED",
            from_state=session.state,
            details={"action": "issue_liveness_challenge", "actor_user_id": actor_user_id},
        )
        db.commit()
        raise InvalidTransitionError(session.state, "issue_liveness_challenge")

    if applicant_ref is not None and applicant_ref.strip():
        session.applicant_ref = applicant_ref.strip()[:128]

    previous = session.liveness_challenge if isinstance(session.liveness_challenge, dict) else {}
    attempts = int(previous.get("attempts", 0))
    if attempts >= cfg.liveness_max_attempts:
        prev_state = session.state
        session.state = KYCState.MANUAL_REVIEW.value
        session.updated_at = _utcnow()
        _purge_document_media(session, cfg)
        record_audit_event(
            db,
            session.id,
            "LIVENESS_ATTEMPTS_EXHAUSTED",
            from_state=prev_state,
            to_state=session.state,
            details={"attempts": attempts, "actor_user_id": actor_user_id},
        )
        db.commit()
        raise LivenessChallengeError(
            "LIVENESS_ATTEMPTS_EXHAUSTED", "Maximum liveness attempts reached; session routed to manual review."
        )

    now = _utcnow()
    expires_at = now + timedelta(seconds=cfg.liveness_challenge_ttl_seconds)
    challenge_id = f"lch_{uuid.uuid4().hex}"
    steps = generate_challenge(cfg.liveness_challenge_length)
    session.liveness_challenge = {
        "challenge_id": challenge_id,
        "steps": list(steps),
        "issued_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "attempts": attempts + 1,
        "status": "ISSUED",
        "storage_key": None,
    }
    session.updated_at = now
    record_audit_event(
        db,
        session.id,
        "LIVENESS_CHALLENGE_ISSUED",
        from_state=session.state,
        to_state=session.state,
        details={
            "challenge_id": challenge_id,
            "attempt": attempts + 1,
            "step_count": len(steps),
            "actor_user_id": actor_user_id,
        },
    )
    db.commit()
    return LivenessChallengeResponse(
        session_id=session.id,
        challenge_id=challenge_id,
        steps=list(steps),  # type: ignore[arg-type]
        issued_at=now,
        expires_at=expires_at,
        attempt=attempts + 1,
        max_attempts=cfg.liveness_max_attempts,
        max_video_bytes=cfg.max_liveness_video_bytes,
        accepted_content_types=sorted(ALLOWED_VIDEO_TYPES),
    )


def _require_uploadable_challenge(
    db: Session,
    session: KYCSession,
    challenge_id: str,
    actor_user_id: str,
) -> dict:
    if session.state != KYCState.DOCUMENTS_SUBMITTED.value:
        record_audit_event(
            db,
            session.id,
            "TRANSITION_REJECTED",
            from_state=session.state,
            details={"action": "upload_liveness_video", "actor_user_id": actor_user_id},
        )
        db.commit()
        raise InvalidTransitionError(session.state, "upload_liveness_video")

    ch = session.liveness_challenge if isinstance(session.liveness_challenge, dict) else None
    error: LivenessChallengeError | None = None
    if ch is None or ch.get("status") is None:
        error = LivenessChallengeError("LIVENESS_CHALLENGE_NOT_ISSUED", "Request a liveness challenge first.")
    elif ch.get("challenge_id") != challenge_id:
        error = LivenessChallengeError("LIVENESS_CHALLENGE_MISMATCH", "Video does not answer the current challenge.")
    elif ch.get("status") != "ISSUED":
        error = LivenessChallengeError("LIVENESS_CHALLENGE_ALREADY_USED", "This challenge has already been answered.")
    elif _challenge_expires_at(ch) <= _utcnow():
        error = LivenessChallengeError("LIVENESS_CHALLENGE_EXPIRED", "Liveness challenge expired; request a new one.")
    if error is not None:
        record_audit_event(
            db,
            session.id,
            "LIVENESS_UPLOAD_REJECTED",
            from_state=session.state,
            details={"reason": error.code, "actor_user_id": actor_user_id},
        )
        db.commit()
        raise error
    assert ch is not None
    return ch


def check_liveness_upload_allowed(
    db: Session,
    session_id: str,
    actor_user_id: str,
    challenge_id: str,
    cfg: Settings = default_settings,
) -> None:
    """Pre-flight ownership/state/challenge check BEFORE any upload bytes are stored."""
    session = _get_owned_session(db, session_id, actor_user_id, cfg=cfg)
    _require_uploadable_challenge(db, session, challenge_id, actor_user_id)


def attach_liveness_video(
    db: Session,
    session_id: str,
    actor_user_id: str,
    challenge_id: str,
    media: StoredMedia,
    cfg: Settings = default_settings,
) -> KYCSessionResponse:
    """Bind a stored challenge video to the session and move it to BIOMETRIC_PENDING.

    The caller must delete `media` if this raises.
    """
    session = _get_owned_session(db, session_id, actor_user_id, cfg=cfg)
    ch = _require_uploadable_challenge(db, session, challenge_id, actor_user_id)

    now = _utcnow()
    # Atomic transition guard: only one concurrent upload may bind to the session.
    claimed = db.execute(
        update(KYCSession)
        .where(KYCSession.id == session.id, KYCSession.state == KYCState.DOCUMENTS_SUBMITTED.value)
        .values(state=KYCState.BIOMETRIC_PENDING.value, updated_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        db.rollback()
        raise LivenessChallengeError("LIVENESS_CHALLENGE_ALREADY_USED", "This challenge has already been answered.")

    session.state = KYCState.BIOMETRIC_PENDING.value
    session.updated_at = now
    session.liveness_challenge = {
        **ch,
        "status": "VIDEO_RECEIVED",
        "storage_key": media.storage_key,
        "video_received_at": now.isoformat(),
    }
    session.capture_metadata = {
        "capture_mode": ACTIVE_CHALLENGE_CAPTURE_MODE,
        "challenge_id": challenge_id,
        "content_type": media.content_type,
        "size_bytes": media.size_bytes,
        "capture_source": "in_app_camera",
        "liveness_verified": False,
        "recorded_at": now.isoformat(),
    }
    record_audit_event(
        db,
        session.id,
        "LIVENESS_VIDEO_RECEIVED",
        from_state=KYCState.DOCUMENTS_SUBMITTED.value,
        to_state=session.state,
        details={
            "challenge_id": challenge_id,
            "size_bytes": media.size_bytes,
            "content_type": media.content_type,
            "actor_user_id": actor_user_id,
        },
    )
    db.commit()
    db.refresh(session)
    return _to_response(session)


def _require_document_uploadable(
    db: Session,
    session: KYCSession,
    side: str,
    document_type: str,
    actor_user_id: str,
) -> None:
    if session.state != KYCState.CREATED.value:
        record_audit_event(
            db,
            session.id,
            "TRANSITION_REJECTED",
            from_state=session.state,
            details={"action": "upload_document_image", "actor_user_id": actor_user_id},
        )
        db.commit()
        raise InvalidTransitionError(session.state, "upload_document_image")
    if side not in DOCUMENT_REQUIRED_SIDES[document_type]:
        raise MediaValidationError(
            "DOCUMENT_SIDE_NOT_ALLOWED", f"Side '{side}' is not used for document type '{document_type}'.", 422
        )
    existing_type = (session.document_media or {}).get("document_type")
    if existing_type and existing_type != document_type:
        raise LivenessChallengeError(
            "DOCUMENT_TYPE_MISMATCH", "All document sides must use the same document type."
        )


def check_document_upload_allowed(
    db: Session,
    session_id: str,
    actor_user_id: str,
    side: str,
    document_type: str,
    cfg: Settings = default_settings,
) -> None:
    """Pre-flight ownership/state/type check BEFORE any upload bytes are stored."""
    session = _get_owned_session(db, session_id, actor_user_id, cfg=cfg)
    _require_document_uploadable(db, session, side, document_type, actor_user_id)


def attach_document_image(
    db: Session,
    session_id: str,
    actor_user_id: str,
    side: str,
    document_type: str,
    media: StoredMedia,
    cfg: Settings = default_settings,
    adapter: Optional[VerificationAdapter] = None,
) -> KYCSessionResponse:
    """Bind an uploaded ID image side; move to DOCUMENTS_SUBMITTED once all required sides exist.

    The caller must delete `media` if this raises.
    """
    session = _get_owned_session(db, session_id, actor_user_id, cfg=cfg)
    _require_document_uploadable(db, session, side, document_type, actor_user_id)

    card_validation: Optional[dict] = None
    if adapter is not None and hasattr(adapter, "validate_document_card"):
        try:
            card_validation = adapter.validate_document_card(media.path, side)
        except ValueError as exc:
            raise MediaValidationError("INVALID_DOCUMENT_CARD", str(exc)) from exc

    media_state = dict(session.document_media or {})
    sides = dict(media_state.get("sides") or {})
    replaced_key = sides.get(side)
    sides[side] = media.storage_key
    now = _utcnow()
    session.document_media = {**media_state, "document_type": document_type, "sides": sides}
    session.updated_at = now
    existing_meta = dict(session.document_metadata or {})
    validations = dict(existing_meta.get("card_validations") or {})
    if card_validation is not None:
        validations[side] = card_validation
    session.document_metadata = {
        **existing_meta,
        "document_type": document_type,
        "document_country": "DZ",
        "source": "upload",
        "sides_received": sorted(sides),
        **({"card_validations": validations} if validations else {}),
    }
    required = DOCUMENT_REQUIRED_SIDES[document_type]
    complete = all(sides.get(s) for s in required)
    if complete:
        # Atomic transition guard against a concurrent fixture submission or second completing upload.
        claimed = db.execute(
            update(KYCSession)
            .where(KYCSession.id == session.id, KYCSession.state == KYCState.CREATED.value)
            .values(state=KYCState.DOCUMENTS_SUBMITTED.value)
            .execution_options(synchronize_session=False)
        ).rowcount
        if claimed != 1:
            db.rollback()
            raise InvalidTransitionError(KYCState.DOCUMENTS_SUBMITTED.value, "upload_document_image")
        mrz_side = "back" if document_type == "national_id" else "front"
        mrz_key = sides.get(mrz_side)
        mrz_payload = None
        if mrz_key:
            try:
                mrz_res = extract_mrz_from_image(resolve_storage_key(cfg.biometric_storage_dir, str(mrz_key)))
                mrz_payload = mrz_res.to_dict()
            except Exception:
                mrz_payload = {"status": "ERROR", "detail": "Unexpected MRZ extraction failure.", "fields": None}
        session.state = KYCState.DOCUMENTS_SUBMITTED.value
        session.document_metadata = {
            **dict(session.document_metadata or {}),
            "recorded_at": now.isoformat(),
            **({"mrz_data": mrz_payload} if mrz_payload is not None else {}),
        }
    record_audit_event(
        db,
        session.id,
        "DOCUMENT_IMAGE_RECEIVED",
        from_state=KYCState.CREATED.value,
        to_state=session.state,
        details={
            "side": side,
            "document_type": document_type,
            "size_bytes": media.size_bytes,
            "content_type": media.content_type,
            "replaced": bool(replaced_key),
            "actor_user_id": actor_user_id,
        },
    )
    db.commit()
    if replaced_key:
        delete_media(resolve_storage_key(cfg.biometric_storage_dir, str(replaced_key)))
    db.refresh(session)
    return _to_response(session)
