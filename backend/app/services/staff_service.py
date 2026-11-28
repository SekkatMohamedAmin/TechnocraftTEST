"""Staff authentication, ABAC, KYC queue, live telemetry, and audit service (DEC-020)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.core.errors import BackendError, SessionNotFoundError
from app.models.audit_event import AuditEvent
from app.models.kyc_session import KYCSession, KYCState
from app.models.login_verification import LoginVerification
from app.models.staff_user import ROLE_DEFAULT_CLEARANCE, ROLE_DEFAULT_PERMISSIONS, StaffUser
from app.models.user import User
from app.schemas.staff import (
    CreateStaffAgentRequest,
    CreateStaffAgentResponse,
    StaffAgentItem,
    StaffAuditEventItem,
    StaffDecisionRequest,
    StaffDecisionResponse,
    StaffKYCQueueItem,
    StaffKYCSessionDetail,
    StaffLoginTrackingItem,
    StaffOwnerProfile,
    StaffTelemetrySummary,
    StaffTokenResponse,
    UpdateStaffAgentRequest,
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
    role: Literal["ADMIN", "SUPERVISOR", "REVIEWER", "AUDITOR"] = "REVIEWER",
    totp_secret: Optional[str] = None,
    department: str = "KYC_OPERATIONS",
    wilaya_scope: str = "ALL",
    clearance_level: Optional[int] = None,
    permissions: Optional[list[str]] = None,
) -> tuple[StaffUser, str]:
    """Create a staff user with ABAC attributes and return (StaffUser, base32_totp_secret)."""
    cleaned = username.strip().lower()
    existing = db.scalar(select(StaffUser).where(StaffUser.username == cleaned))
    if existing is not None:
        raise BackendError("STAFF_EXISTS", f"Staff username '{cleaned}' already exists.", 409)

    secret = totp_secret or generate_totp_secret()
    eff_clearance = clearance_level if clearance_level is not None else ROLE_DEFAULT_CLEARANCE.get(role, 2)
    eff_perms = permissions if permissions is not None else list(ROLE_DEFAULT_PERMISSIONS.get(role, []))
    staff = StaffUser(
        id=f"stf_{uuid.uuid4().hex[:12]}",
        username=cleaned,
        role=role,
        department=department,
        wilaya_scope=wilaya_scope,
        clearance_level=eff_clearance,
        permissions=eff_perms,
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
        details={"role": staff.role, "department": staff.department, "clearance_level": staff.clearance_level},
    )
    db.commit()
    return StaffTokenResponse(
        access_token=token,
        expires_in=expires_in,
        staff_id=staff.id,
        username=staff.username,
        role=staff.role,
        department=staff.department,
        wilaya_scope=staff.wilaya_scope,
        clearance_level=staff.clearance_level,
        permissions=staff.effective_permissions(),
    )


def _applicant_display(s: KYCSession, user: Optional[User] = None) -> Optional[str]:
    if user is not None:
        parts = [p for p in (user.full_name, user.customer_number, user.email) if p]
        if parts:
            return " · ".join(parts[:2])
    if s.applicant_ref and s.applicant_ref.strip():
        return s.applicant_ref.strip()
    mrz_fields = ((s.document_metadata or {}).get("mrz_data") or {}).get("fields") or {}
    surname = str(mrz_fields.get("surname") or "").strip()
    given = str(mrz_fields.get("given_names") or "").strip()
    mrz_name = " ".join(p for p in (given, surname) if p).strip()
    return mrz_name or None


def _to_queue_item(
    s: KYCSession, *, include_pipeline: bool = True, user: Optional[User] = None
) -> StaffKYCQueueItem:
    doc_type = (s.document_metadata or {}).get("document_type")
    return StaffKYCQueueItem(
        session_id=s.id,
        owner_user_id=s.owner_user_id,
        state=s.state,
        applicant_ref=s.applicant_ref,
        applicant_display=_applicant_display(s, user),
        document_type=str(doc_type) if doc_type else None,
        created_at=_ensure_utc(s.created_at),
        updated_at=_ensure_utc(s.updated_at),
        expires_at=_ensure_utc(s.expires_at),
        reviewed_by_staff_id=s.reviewed_by_staff_id,
        reviewed_at=_ensure_utc(s.reviewed_at) if s.reviewed_at else None,
        review_decision_note=s.review_decision_note,
        verification_result=s.verification_result,
        pipeline_result=s.pipeline_result if include_pipeline else None,
    )


def _score_of(s: KYCSession, key: str) -> float:
    val = (s.pipeline_result or {}).get(key)
    return float(val) if isinstance(val, (int, float)) else -1.0


def list_kyc_queue(
    db: Session,
    state_filter: Optional[str] = KYCState.MANUAL_REVIEW.value,
    q: Optional[str] = None,
    document_type: Optional[str] = None,
    reason: Optional[str] = None,
    min_similarity: Optional[float] = None,
    max_similarity: Optional[float] = None,
    reviewed_by: Optional[str] = None,
    sort_by: str = "updated_at",
    sort_dir: str = "desc",
    limit: int = 50,
    offset: int = 0,
    include_pipeline: bool = True,
) -> list[StaffKYCQueueItem]:
    stmt = select(KYCSession)
    if state_filter and state_filter != "ALL":
        stmt = stmt.where(KYCSession.state == state_filter)
    if reviewed_by:
        stmt = stmt.where(KYCSession.reviewed_by_staff_id == reviewed_by)

    rows = db.scalars(stmt.order_by(KYCSession.updated_at.desc())).all()
    users_by_id: dict[str, User] = {}
    owner_ids = {s.owner_user_id for s in rows if not s.owner_user_id.startswith("onb_")}
    if owner_ids:
        for u in db.scalars(select(User).where(User.id.in_(owner_ids))).all():
            users_by_id[u.id] = u

    needle = q.strip().lower() if q else ""
    reason_needle = reason.strip().lower() if reason else ""
    filtered: list[KYCSession] = []
    for s in rows:
        doc_meta = s.document_metadata or {}
        pipe = s.pipeline_result or {}
        ver = s.verification_result or {}
        if document_type and document_type != "ALL":
            if str(doc_meta.get("document_type", "")).lower() != document_type.lower():
                continue
        if reason_needle:
            r_text = f"{pipe.get('reason', '')} {ver.get('reason', '')}".lower()
            if reason_needle not in r_text:
                continue
        sim = pipe.get("face_similarity")
        if min_similarity is not None and (not isinstance(sim, (int, float)) or sim < min_similarity):
            continue
        if max_similarity is not None and (not isinstance(sim, (int, float)) or sim > max_similarity):
            continue
        if needle:
            u = users_by_id.get(s.owner_user_id)
            mrz_fields = (doc_meta.get("mrz_data") or {}).get("fields") or {}
            haystack = " ".join(
                [
                    s.id,
                    s.owner_user_id,
                    s.applicant_ref or "",
                    s.state,
                    str(pipe.get("decision", "")),
                    str(pipe.get("reason", "")),
                    str(ver.get("reason", "")),
                    u.customer_number if u else "",
                    u.email or "" if u else "",
                    u.full_name or "" if u else "",
                    str(mrz_fields.get("surname", "")),
                    str(mrz_fields.get("given_names", "")),
                    str(mrz_fields.get("document_number", "")),
                ]
            ).lower()
            if needle not in haystack:
                continue
        filtered.append(s)

    reverse = sort_dir.lower() != "asc"
    if sort_by == "created_at":
        filtered.sort(key=lambda s: _ensure_utc(s.created_at), reverse=reverse)
    elif sort_by == "expires_at":
        filtered.sort(key=lambda s: _ensure_utc(s.expires_at), reverse=reverse)
    elif sort_by in ("face_similarity", "liveness_score", "quality_score"):
        filtered.sort(key=lambda s: _score_of(s, sort_by), reverse=reverse)
    else:
        filtered.sort(key=lambda s: _ensure_utc(s.updated_at), reverse=reverse)

    sliced = filtered[offset : offset + limit]
    return [_to_queue_item(s, include_pipeline=include_pipeline, user=users_by_id.get(s.owner_user_id)) for s in sliced]


def get_kyc_session_detail(
    db: Session,
    session_id: str,
    *,
    include_pipeline: bool = True,
    include_documents: bool = True,
) -> StaffKYCSessionDetail:
    s = db.get(KYCSession, session_id)
    if s is None:
        raise SessionNotFoundError(session_id)
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.session_id == session_id).order_by(AuditEvent.created_at.asc())
    ).all()
    user = db.get(User, s.owner_user_id)
    owner_profile = (
        StaffOwnerProfile(
            user_id=user.id,
            customer_number=user.customer_number,
            email=user.email,
            full_name=user.full_name,
            status=user.status,
            failed_biometric_logins=user.failed_biometric_logins,
        )
        if user is not None
        else None
    )
    base = _to_queue_item(s, include_pipeline=include_pipeline, user=user)
    return StaffKYCSessionDetail(
        **base.model_dump(),
        document_metadata=s.document_metadata if include_documents else None,
        capture_metadata=s.capture_metadata if include_documents else None,
        dossier_id=s.dossier_id,
        owner_profile=owner_profile,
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
    if staff_role in ("ADMIN", "SUPERVISOR"):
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
    owner = db.get(User, s.owner_user_id)
    if payload.decision == "APPROVE":
        # The applicant still has to submit the dossier: give them a fresh onboarding window,
        # otherwise their next call would expire the session the reviewer just approved.
        s.expires_at = now + timedelta(minutes=cfg.kyc_session_ttl_minutes)
        if owner is not None:
            owner.kyc_badge = "APPROVED"
            owner.updated_at = now
    else:
        # Data minimisation: a rejected applicant's media and face template are not kept.
        from app.services.kyc_service import purge_session_biometrics

        purge_session_biometrics(s, cfg)
        s.verification_result = {
            **dict(s.verification_result or {}),
            "overall_status": "REJECTED",
            "reason": "MANUAL_REVIEW_REJECTED",
        }
        if owner is not None:
            owner.kyc_badge = "REJECTED"
            owner.updated_at = now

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


def list_audit_events(
    db: Session,
    q: Optional[str] = None,
    event_type: Optional[str] = None,
    session_id: Optional[str] = None,
    sort_dir: str = "desc",
    limit: int = 100,
    offset: int = 0,
) -> list[StaffAuditEventItem]:
    stmt = select(AuditEvent)
    if event_type and event_type != "ALL":
        stmt = stmt.where(AuditEvent.event_type == event_type)
    if session_id:
        stmt = stmt.where(AuditEvent.session_id == session_id)
    order_col = AuditEvent.created_at.asc() if sort_dir.lower() == "asc" else AuditEvent.created_at.desc()
    rows = db.scalars(stmt.order_by(order_col)).all()
    if q:
        needle = q.strip().lower()
        rows = [
            e
            for e in rows
            if needle
            in " ".join(
                [
                    e.id,
                    e.event_type,
                    e.session_id or "",
                    e.actor_user_id or "",
                    e.resource_id or "",
                    str(e.details or ""),
                ]
            ).lower()
        ]
    rows = rows[offset : offset + limit]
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


def _to_agent_item(s: StaffUser) -> StaffAgentItem:
    return StaffAgentItem(
        staff_id=s.id,
        username=s.username,
        role=s.role,
        department=s.department,
        wilaya_scope=s.wilaya_scope,
        clearance_level=s.clearance_level,
        permissions=s.effective_permissions(),
        active=s.active,
        created_at=_ensure_utc(s.created_at),
        updated_at=_ensure_utc(s.updated_at),
    )


def list_staff_agents(
    db: Session,
    q: Optional[str] = None,
    role: Optional[str] = None,
    department: Optional[str] = None,
    active: Optional[bool] = None,
) -> list[StaffAgentItem]:
    stmt = select(StaffUser)
    if role and role != "ALL":
        stmt = stmt.where(StaffUser.role == role)
    if department and department != "ALL":
        stmt = stmt.where(StaffUser.department == department)
    if active is not None:
        stmt = stmt.where(StaffUser.active == active)
    rows = db.scalars(stmt.order_by(StaffUser.created_at.desc())).all()
    if q:
        needle = q.strip().lower()
        rows = [
            s
            for s in rows
            if needle in f"{s.id} {s.username} {s.role} {s.department} {s.wilaya_scope}".lower()
        ]
    return [_to_agent_item(s) for s in rows]


def create_staff_agent(
    db: Session,
    actor_staff_id: str,
    payload: CreateStaffAgentRequest,
) -> CreateStaffAgentResponse:
    staff, secret = seed_staff_user(
        db,
        username=payload.username,
        password=payload.password,
        role=payload.role,
        department=payload.department,
        wilaya_scope=payload.wilaya_scope,
        clearance_level=payload.clearance_level,
        permissions=payload.permissions,
    )
    record_audit_event(
        db,
        session_id=None,
        event_type="STAFF_AGENT_CREATED",
        actor_user_id=actor_staff_id,
        resource_type="staff_user",
        resource_id=staff.id,
        details={
            "username": staff.username,
            "role": staff.role,
            "department": staff.department,
            "clearance_level": staff.clearance_level,
        },
    )
    db.commit()
    item = _to_agent_item(staff)
    return CreateStaffAgentResponse(
        **item.model_dump(),
        totp_secret=secret,
        otpauth_uri=f"otpauth://totp/BEA-Staff:{staff.username}?secret={secret}&issuer=BEA-Staff",
    )


def update_staff_agent(
    db: Session,
    actor_staff_id: str,
    target_staff_id: str,
    payload: UpdateStaffAgentRequest,
) -> StaffAgentItem:
    staff = db.get(StaffUser, target_staff_id)
    if staff is None:
        raise BackendError("STAFF_NOT_FOUND", "Staff agent not found.", 404)
    if payload.active is False and staff.id == actor_staff_id:
        raise BackendError("SELF_DEACTIVATION_FORBIDDEN", "You cannot deactivate your own admin account.", 409)

    if payload.role is not None:
        staff.role = payload.role
        if payload.permissions is None:
            staff.permissions = list(ROLE_DEFAULT_PERMISSIONS.get(payload.role, []))
        if payload.clearance_level is None:
            staff.clearance_level = ROLE_DEFAULT_CLEARANCE.get(payload.role, staff.clearance_level)
    if payload.department is not None:
        staff.department = payload.department
    if payload.wilaya_scope is not None:
        staff.wilaya_scope = payload.wilaya_scope
    if payload.clearance_level is not None:
        staff.clearance_level = payload.clearance_level
    if payload.permissions is not None:
        staff.permissions = list(payload.permissions)
    if payload.active is not None:
        staff.active = payload.active
    staff.updated_at = _utcnow()

    record_audit_event(
        db,
        session_id=None,
        event_type="STAFF_AGENT_UPDATED",
        actor_user_id=actor_staff_id,
        resource_type="staff_user",
        resource_id=staff.id,
        details={
            "role": staff.role,
            "department": staff.department,
            "clearance_level": staff.clearance_level,
            "active": staff.active,
        },
    )
    db.commit()
    db.refresh(staff)
    return _to_agent_item(staff)


def list_login_verifications(
    db: Session,
    q: Optional[str] = None,
    status_filter: Optional[str] = None,
    sort_dir: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> list[StaffLoginTrackingItem]:
    stmt = select(LoginVerification)
    if status_filter and status_filter != "ALL":
        stmt = stmt.where(LoginVerification.status == status_filter)
    order_col = LoginVerification.issued_at.asc() if sort_dir.lower() == "asc" else LoginVerification.issued_at.desc()
    rows = db.scalars(stmt.order_by(order_col)).all()
    user_ids = {lv.user_id for lv in rows}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()} if user_ids else {}

    out: list[StaffLoginTrackingItem] = []
    needle = q.strip().lower() if q else ""
    for lv in rows:
        u = users.get(lv.user_id)
        if needle:
            haystack = " ".join(
                [
                    lv.id,
                    lv.user_id,
                    lv.status,
                    u.customer_number if u else "",
                    u.email or "" if u else "",
                    u.full_name or "" if u else "",
                ]
            ).lower()
            if needle not in haystack:
                continue
        out.append(
            StaffLoginTrackingItem(
                login_verification_id=lv.id,
                user_id=lv.user_id,
                customer_number=u.customer_number if u else None,
                email=u.email if u else None,
                full_name=u.full_name if u else None,
                user_status=u.status if u else None,
                status=lv.status,
                attempts=lv.attempts,
                issued_at=_ensure_utc(lv.issued_at),
                expires_at=_ensure_utc(lv.expires_at),
                verified_at=_ensure_utc(lv.verified_at) if lv.verified_at else None,
                result=lv.result,
            )
        )
    return out[offset : offset + limit]


def get_telemetry_summary(db: Session) -> StaffTelemetrySummary:
    sessions = db.scalars(select(KYCSession)).all()
    cutoff = _utcnow() - timedelta(hours=24)
    logins = db.scalars(select(LoginVerification).where(LoginVerification.issued_at >= cutoff)).all()
    locked_users = db.scalars(select(User).where(User.status == "LOCKED_REVERIFY")).all()

    return StaffTelemetrySummary(
        total_sessions=len(sessions),
        manual_review_count=sum(1 for s in sessions if s.state == KYCState.MANUAL_REVIEW.value),
        approved_count=sum(1 for s in sessions if s.state == KYCState.BIOMETRIC_APPROVED.value),
        rejected_count=sum(1 for s in sessions if s.state == KYCState.BIOMETRIC_REJECTED.value),
        in_progress_count=sum(
            1
            for s in sessions
            if s.state
            in (KYCState.CREATED.value, KYCState.DOCUMENTS_SUBMITTED.value, KYCState.BIOMETRIC_PENDING.value, KYCState.VERIFYING.value)
        ),
        submitted_count=sum(1 for s in sessions if s.state == KYCState.SUBMITTED.value),
        total_logins_24h=len(logins),
        approved_logins_24h=sum(1 for l in logins if l.status in ("APPROVED", "CONSUMED")),
        rejected_logins_24h=sum(1 for l in logins if l.status == "REJECTED"),
        locked_users_count=len(locked_users),
    )
