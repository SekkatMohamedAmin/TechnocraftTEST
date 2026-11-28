"""Staff authentication, KYC manual-review queue, and audit log service (DEC-020)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.core.errors import BackendError, SessionNotFoundError
from app.models.audit_event import AuditEvent
from app.models.kyc_session import KYCSession, KYCState
from app.models.staff_user import StaffUser
from app.models.user import User
from app.schemas.staff import (
    StaffAuditEventItem,
    StaffDecisionRequest,
    StaffDecisionResponse,
    StaffKYCQueueItem,
    StaffKYCSessionDetail,
    StaffTokenResponse,
)
from app.security.jwt import create_access_token
from app.security.staff_crypto import generate_totp_secret, hash_password, verify_password, verify_totp
from app.services.audit_service import record_audit_event


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def seed_staff_user(
    db: Session,
    username: str,
    password: str,
    role: Literal["ADMIN", "REVIEWER"] = "REVIEWER",
    totp_secret: Optional[str] = None,
) -> tuple[StaffUser, str]:
    """Create a CLI-seeded staff user and return (StaffUser, base32_totp_secret)."""
    cleaned = username.strip().lower()
    existing = db.scalar(select(StaffUser).where(StaffUser.username == cleaned))
    if existing is not None:
        raise BackendError("STAFF_EXISTS", f"Staff username '{cleaned}' already exists.", 409)

    secret = totp_secret or generate_totp_secret()
    staff = StaffUser(
        id=f"stf_{uuid.uuid4().hex[:12]}",
        username=cleaned,
        role=role,
        password_hash=hash_password(password),
        totp_secret=secret,
        active=True,
    )
    db.add(staff)
    db.commit()
    db.refresh(staff)
    return staff, secret


def authenticate_staff(
    db: Session,
    username: str,
    password: str,
    totp_code: str,
    cfg: Settings = default_settings,
) -> StaffTokenResponse:
    cleaned = username.strip().lower()
    staff = db.scalar(select(StaffUser).where(StaffUser.username == cleaned))
    if (
        staff is None
        or not staff.active
        or not verify_password(password, staff.password_hash)
        or not verify_totp(staff.totp_secret, totp_code)
    ):
        raise BackendError("INVALID_STAFF_CREDENTIALS", "Invalid username, password, or TOTP code.", 401)

    token, expires_in = create_access_token(staff.id, cfg=cfg, token_use="staff")
    record_audit_event(
        db,
        session_id=None,
        event_type="STAFF_LOGIN_SUCCEEDED",
        actor_user_id=staff.id,
        resource_type="staff_user",
        resource_id=staff.id,
        details={"role": staff.role},
    )
    db.commit()
    return StaffTokenResponse(
        access_token=token,
        expires_in=expires_in,
        staff_id=staff.id,
        username=staff.username,
        role=staff.role,
    )


def _to_queue_item(s: KYCSession) -> StaffKYCQueueItem:
    return StaffKYCQueueItem(
        session_id=s.id,
        owner_user_id=s.owner_user_id,
        state=s.state,
        applicant_ref=s.applicant_ref,
        created_at=_ensure_utc(s.created_at),
        updated_at=_ensure_utc(s.updated_at),
        expires_at=_ensure_utc(s.expires_at),
        reviewed_by_staff_id=s.reviewed_by_staff_id,
        reviewed_at=_ensure_utc(s.reviewed_at) if s.reviewed_at else None,
        review_decision_note=s.review_decision_note,
        verification_result=s.verification_result,
        pipeline_result=s.pipeline_result,
    )


def list_kyc_queue(
    db: Session,
    state_filter: Optional[str] = KYCState.MANUAL_REVIEW.value,
    limit: int = 50,
) -> list[StaffKYCQueueItem]:
    stmt = select(KYCSession)
    if state_filter and state_filter != "ALL":
        stmt = stmt.where(KYCSession.state == state_filter)
    rows = db.scalars(stmt.order_by(KYCSession.updated_at.desc()).limit(limit)).all()
    return [_to_queue_item(s) for s in rows]


def get_kyc_session_detail(db: Session, session_id: str) -> StaffKYCSessionDetail:
    s = db.get(KYCSession, session_id)
    if s is None:
        raise SessionNotFoundError(session_id)
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.session_id == session_id).order_by(AuditEvent.created_at.asc())
    ).all()
    base = _to_queue_item(s)
    return StaffKYCSessionDetail(
        **base.model_dump(),
        document_metadata=s.document_metadata,
        capture_metadata=s.capture_metadata,
        dossier_id=s.dossier_id,
        audit_events=[
            StaffAuditEventItem(
                id=e.id,
                session_id=e.session_id,
                actor_user_id=e.actor_user_id,
                resource_type=e.resource_type,
                resource_id=e.resource_id,
                event_type=e.event_type,
                from_state=e.from_state,
                to_state=e.to_state,
                details=e.details,
                created_at=_ensure_utc(e.created_at),
            )
            for e in events
        ],
    )


def decide_kyc_session(
    db: Session,
    session_id: str,
    staff_id: str,
    staff_role: str,
    payload: StaffDecisionRequest,
    cfg: Settings = default_settings,
) -> StaffDecisionResponse:
    s = db.get(KYCSession, session_id)
    if s is None:
        raise SessionNotFoundError(session_id)

    allowed_states = {KYCState.MANUAL_REVIEW.value}
    if staff_role == "ADMIN":
        allowed_states.add(KYCState.BIOMETRIC_REJECTED.value)

    if s.state not in allowed_states:
        raise BackendError(
            "INVALID_REVIEW_STATE",
            f"Session in state '{s.state}' cannot be reviewed by role '{staff_role}'.",
            409,
        )

    prev = s.state
    now = _utcnow()
    s.state = (
        KYCState.BIOMETRIC_APPROVED.value
        if payload.decision == "APPROVE"
        else KYCState.BIOMETRIC_REJECTED.value
    )
    s.reviewed_by_staff_id = staff_id
    s.reviewed_at = now
    s.review_decision_note = payload.note.strip()
    s.updated_at = now
    if payload.decision == "APPROVE":
        # The applicant still has to submit the dossier: give them a fresh onboarding window,
        # otherwise their next call would expire the session the reviewer just approved.
        s.expires_at = now + timedelta(minutes=cfg.kyc_session_ttl_minutes)
    else:
        # Data minimisation: a rejected applicant's media and face template are not kept.
        from app.services.kyc_service import purge_session_biometrics

        purge_session_biometrics(s, cfg)

    record_audit_event(
        db,
        session_id=s.id,
        event_type="STAFF_KYC_APPROVED" if payload.decision == "APPROVE" else "STAFF_KYC_REJECTED",
        actor_user_id=staff_id,
        resource_type="kyc_session",
        resource_id=s.id,
        from_state=prev,
        to_state=s.state,
        details={"note": s.review_decision_note, "staff_role": staff_role},
    )
    db.commit()
    return StaffDecisionResponse(
        session_id=s.id,
        state=s.state,
        reviewed_by_staff_id=staff_id,
        reviewed_at=now,
        review_decision_note=s.review_decision_note,
    )


def list_audit_events(db: Session, limit: int = 100) -> list[StaffAuditEventItem]:
    rows = db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit)).all()
    return [
        StaffAuditEventItem(
            id=e.id,
            session_id=e.session_id,
            actor_user_id=e.actor_user_id,
            resource_type=e.resource_type,
            resource_id=e.resource_id,
            event_type=e.event_type,
            from_state=e.from_state,
            to_state=e.to_state,
            details=e.details,
            created_at=_ensure_utc(e.created_at),
        )
        for e in rows
    ]


def unlock_customer_account(db: Session, user_id: str, staff_id: str) -> dict[str, str]:
    user = db.get(User, user_id)
    if user is None:
        raise BackendError("USER_NOT_FOUND", "Customer account not found.", 404)
    user.status = "ACTIVE"
    user.failed_biometric_logins = 0
    record_audit_event(
        db,
        session_id=None,
        event_type="STAFF_ACCOUNT_UNLOCKED",
        actor_user_id=staff_id,
        resource_type="user",
        resource_id=user.id,
        details={"customer_number": user.customer_number},
    )
    db.commit()
    return {"user_id": user.id, "status": user.status}
