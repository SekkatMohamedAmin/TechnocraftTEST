"""Server-authoritative KYC session state machine, ownership, and business logic."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.ai.verification_adapter import VerificationAdapter
from app.core.config import Settings, settings as default_settings
from app.core.errors import (
    ForbiddenError,
    InvalidTransitionError,
    SessionExpiredError,
    SessionNotFoundError,
)
from app.models.kyc_session import KYCSession, KYCState
from app.schemas.kyc import (
    CreateSessionRequest,
    KYCSessionResponse,
    SubmitCapturesRequest,
    SubmitDocumentsRequest,
    SubmitDossierRequest,
    SubmitDossierResponse,
)
from app.services.audit_service import record_audit_event

PERMITTED_ACTIONS: dict[str, list[str]] = {
    KYCState.CREATED.value: ["submit_documents"],
    KYCState.DOCUMENTS_SUBMITTED.value: ["submit_captures"],
    KYCState.BIOMETRIC_PENDING.value: ["verify_biometrics"],
    KYCState.BIOMETRIC_APPROVED.value: ["submit_dossier"],
    KYCState.BIOMETRIC_REJECTED.value: [],
    KYCState.MANUAL_REVIEW.value: [],
    KYCState.SUBMITTED.value: [],
    KYCState.EXPIRED.value: [],
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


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
        verification_result=session.verification_result,
        dossier_id=session.dossier_id,
    )


def _get_owned_session(
    db: Session,
    session_id: str,
    actor_user_id: str,
    raise_on_expired: bool = True,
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

    if _ensure_utc(session.expires_at) <= _utcnow():
        prev = session.state
        session.state = KYCState.EXPIRED.value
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


def get_session(db: Session, session_id: str, actor_user_id: str) -> KYCSessionResponse:
    session = _get_owned_session(db, session_id, actor_user_id, raise_on_expired=False)
    return _to_response(session)


def submit_documents(
    db: Session,
    session_id: str,
    actor_user_id: str,
    payload: SubmitDocumentsRequest,
) -> KYCSessionResponse:
    session = _get_owned_session(db, session_id, actor_user_id)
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
) -> KYCSessionResponse:
    session = _get_owned_session(db, session_id, actor_user_id)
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
) -> KYCSessionResponse:
    session = _get_owned_session(db, session_id, actor_user_id)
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

    outcome = adapter.verify_session(
        session_id=session.id,
        document_metadata=session.document_metadata or {},
        capture_metadata=session.capture_metadata or {},
    )

    prev = session.state
    if outcome.overall_status == "APPROVED":
        next_state = KYCState.BIOMETRIC_APPROVED.value
    elif outcome.overall_status == "REJECTED":
        next_state = KYCState.BIOMETRIC_REJECTED.value
    else:
        next_state = KYCState.MANUAL_REVIEW.value

    session.verification_result = outcome.model_dump(mode="json")
    session.state = next_state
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
) -> SubmitDossierResponse:
    session = _get_owned_session(db, session_id, actor_user_id)
    if session.state != KYCState.BIOMETRIC_APPROVED.value:
        detail = (
            "Session is held in MANUAL_REVIEW and cannot be auto-submitted."
            if session.state == KYCState.MANUAL_REVIEW.value
            else "Biometric verification approval is required before dossier submission."
        )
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
    now = _utcnow()
    dossier_id = f"kyc_dos_{uuid.uuid4().hex[:12]}"
    session.dossier_id = dossier_id
    session.state = KYCState.SUBMITTED.value
    record_audit_event(
        db,
        session.id,
        "DOSSIER_SUBMITTED",
        from_state=prev,
        to_state=session.state,
        details={
            "dossier_id": dossier_id,
            "personal_info_keys": sorted(payload.personal_information.keys()),
            "actor_user_id": actor_user_id,
        },
    )
    db.commit()
    return SubmitDossierResponse(
        session_id=session.id,
        dossier_id=dossier_id,
        state=session.state,
        submitted_at=now,
    )
