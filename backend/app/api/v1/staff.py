"""Staff review portal API v1: ABAC, search/sort, live onboarding/login tracking, agents, audit."""

from __future__ import annotations

import asyncio
import json
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_db
from app.schemas.staff import (
    CreateStaffAgentRequest,
    CreateStaffAgentResponse,
    StaffAgentItem,
    StaffAuditEventItem,
    StaffDecisionRequest,
    StaffDecisionResponse,
    StaffKYCQueueItem,
    StaffKYCSessionDetail,
    StaffLoginRequest,
    StaffLoginTrackingItem,
    StaffProfileResponse,
    StaffTelemetrySummary,
    StaffTokenResponse,
    UpdateStaffAgentRequest,
)
from app.security.deps import (
    AuthenticatedStaff,
    get_current_staff_user,
    get_settings,
    require_staff_permission,
)
from app.services import staff_service

router = APIRouter(prefix="/staff", tags=["staff"])


@router.post("/login", response_model=StaffTokenResponse)
def staff_login(
    payload: StaffLoginRequest,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
) -> StaffTokenResponse:
    return staff_service.authenticate_staff(
        db, username=payload.username, password=payload.password, totp_code=payload.totp_code, cfg=cfg
    )


@router.get("/me", response_model=StaffProfileResponse)
def staff_me(staff: AuthenticatedStaff = Depends(get_current_staff_user)) -> StaffProfileResponse:
    return StaffProfileResponse(
        staff_id=staff.staff_id,
        username=staff.username,
        role=staff.role,
        department=staff.department,
        wilaya_scope=staff.wilaya_scope,
        clearance_level=staff.clearance_level,
        permissions=list(staff.permissions),
    )


@router.get("/kyc/queue", response_model=list[StaffKYCQueueItem])
def get_kyc_queue(
    state: Optional[str] = Query(default="MANUAL_REVIEW"),
    q: Optional[str] = Query(default=None),
    document_type: Optional[str] = Query(default=None),
    reason: Optional[str] = Query(default=None),
    min_similarity: Optional[float] = Query(default=None),
    max_similarity: Optional[float] = Query(default=None),
    reviewed_by: Optional[str] = Query(default=None),
    sort_by: str = Query(default="updated_at"),
    sort_dir: str = Query(default="desc"),
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("kyc:read", min_clearance=1)),
) -> list[StaffKYCQueueItem]:
    return staff_service.list_kyc_queue(
        db,
        state_filter=state,
        q=q,
        document_type=document_type,
        reason=reason,
        min_similarity=min_similarity,
        max_similarity=max_similarity,
        reviewed_by=reviewed_by,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
        include_pipeline=staff.has_permission("ai_scores:read"),
    )


@router.get("/kyc/queue/stream")
async def stream_kyc_queue(
    state: Optional[str] = Query(default="MANUAL_REVIEW"),
    once: bool = Query(default=False),
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("kyc:read", min_clearance=1)),
) -> StreamingResponse:
    """Server-Sent Events stream of KYC queue snapshots for live staff portal updates."""
    include_pipeline = staff.has_permission("ai_scores:read")

    async def event_generator():
        last_sig: Optional[str] = None
        while True:
            # Release any previous read transaction/identity map cache so new DB commits appear immediately.
            db.rollback()
            items = staff_service.list_kyc_queue(
                db, state_filter=state, limit=50, include_pipeline=include_pipeline
            )
            payload = [i.model_dump(mode="json") for i in items]
            sig = json.dumps(
                [
                    (
                        i["session_id"],
                        i["state"],
                        i["updated_at"],
                        i.get("applicant_ref"),
                        i.get("review_decision_note"),
                    )
                    for i in payload
                ]
            )
            if sig != last_sig:
                last_sig = sig
                yield f"event: queue_update\ndata: {json.dumps(payload)}\n\n"
            else:
                yield ": keepalive\n\n"
            if once:
                break
            await asyncio.sleep(1.0)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/kyc/sessions/{session_id}", response_model=StaffKYCSessionDetail)
def get_kyc_detail(
    session_id: str,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("kyc:read", min_clearance=1)),
) -> StaffKYCSessionDetail:
    return staff_service.get_kyc_session_detail(
        db,
        session_id,
        include_pipeline=staff.has_permission("ai_scores:read"),
        include_documents=staff.has_permission("documents:inspect"),
    )


@router.post("/kyc/sessions/{session_id}/decision", response_model=StaffDecisionResponse)
def decide_kyc(
    session_id: str,
    payload: StaffDecisionRequest,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("kyc:decide", min_clearance=2)),
    cfg: Settings = Depends(get_settings),
) -> StaffDecisionResponse:
    return staff_service.decide_kyc_session(
        db, session_id=session_id, staff_id=staff.staff_id, staff_role=staff.role, payload=payload, cfg=cfg
    )


@router.get("/audit/events", response_model=list[StaffAuditEventItem])
def get_staff_audit_events(
    q: Optional[str] = Query(default=None),
    event_type: Optional[str] = Query(default=None),
    session_id: Optional[str] = Query(default=None),
    sort_dir: str = Query(default="desc"),
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    _staff: AuthenticatedStaff = Depends(require_staff_permission("audit:read", min_clearance=1)),
) -> list[StaffAuditEventItem]:
    return staff_service.list_audit_events(
        db, q=q, event_type=event_type, session_id=session_id, sort_dir=sort_dir, limit=limit, offset=offset
    )


@router.post("/users/{user_id}/unlock")
def unlock_user(
    user_id: str,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("users:unlock", min_clearance=3)),
) -> dict[str, str]:
    return staff_service.unlock_customer_account(db, user_id=user_id, staff_id=staff.staff_id)


@router.get("/agents", response_model=list[StaffAgentItem])
def list_agents(
    q: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    department: Optional[str] = Query(default=None),
    active: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
    _staff: AuthenticatedStaff = Depends(require_staff_permission("staff:manage", min_clearance=3)),
) -> list[StaffAgentItem]:
    return staff_service.list_staff_agents(db, q=q, role=role, department=department, active=active)


@router.post("/agents", response_model=CreateStaffAgentResponse, status_code=201)
def create_agent(
    payload: CreateStaffAgentRequest,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("staff:manage", min_clearance=3)),
) -> CreateStaffAgentResponse:
    return staff_service.create_staff_agent(db, actor_staff_id=staff.staff_id, payload=payload)


@router.patch("/agents/{staff_id}", response_model=StaffAgentItem)
def update_agent(
    staff_id: str,
    payload: UpdateStaffAgentRequest,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("staff:manage", min_clearance=3)),
) -> StaffAgentItem:
    return staff_service.update_staff_agent(db, actor_staff_id=staff.staff_id, target_staff_id=staff_id, payload=payload)


@router.get("/logins", response_model=list[StaffLoginTrackingItem])
def list_logins(
    q: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    sort_dir: str = Query(default="desc"),
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    _staff: AuthenticatedStaff = Depends(require_staff_permission("logins:read", min_clearance=1)),
) -> list[StaffLoginTrackingItem]:
    return staff_service.list_login_verifications(
        db, q=q, status_filter=status, sort_dir=sort_dir, limit=limit, offset=offset
    )


@router.get("/telemetry/summary", response_model=StaffTelemetrySummary)
def get_telemetry_summary(
    db: Session = Depends(get_db),
    _staff: AuthenticatedStaff = Depends(require_staff_permission("kyc:read", min_clearance=1)),
) -> StaffTelemetrySummary:
    return staff_service.get_telemetry_summary(db)


@router.get("/telemetry/stream")
async def stream_telemetry(
    once: bool = Query(default=False),
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(require_staff_permission("kyc:read", min_clearance=1)),
) -> StreamingResponse:
    """Real-time SSE stream combining onboarding summary, recent KYC sessions, and biometric logins."""
    include_pipeline = staff.has_permission("ai_scores:read")
    can_read_logins = staff.has_permission("logins:read")

    async def event_generator():
        last_sig: Optional[str] = None
        while True:
            db.rollback()
            summary = staff_service.get_telemetry_summary(db).model_dump(mode="json")
            sessions = [
                i.model_dump(mode="json")
                for i in staff_service.list_kyc_queue(
                    db, state_filter="ALL", limit=30, include_pipeline=include_pipeline
                )
            ]
            logins = (
                [i.model_dump(mode="json") for i in staff_service.list_login_verifications(db, limit=25)]
                if can_read_logins
                else []
            )
            payload = {"summary": summary, "recent_sessions": sessions, "recent_logins": logins}
            sig = json.dumps(
                [
                    summary,
                    [
                        (
                            s["session_id"],
                            s["state"],
                            s["updated_at"],
                            s.get("applicant_ref"),
                            s.get("review_decision_note"),
                        )
                        for s in sessions
                    ],
                    [(l["login_verification_id"], l["status"], l["attempts"]) for l in logins],
                ]
            )
            if sig != last_sig:
                last_sig = sig
                yield f"event: telemetry_update\ndata: {json.dumps(payload)}\n\n"
            else:
                yield ": keepalive\n\n"
            if once:
                break
            await asyncio.sleep(1.0)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
