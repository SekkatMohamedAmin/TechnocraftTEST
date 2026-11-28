"""Staff review portal API v1: login (scrypt+TOTP), KYC queue, SSE stream, decisions, audit."""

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
    StaffAuditEventItem,
    StaffDecisionRequest,
    StaffDecisionResponse,
    StaffKYCQueueItem,
    StaffKYCSessionDetail,
    StaffLoginRequest,
    StaffProfileResponse,
    StaffTokenResponse,
)
from app.security.deps import (
    AuthenticatedStaff,
    get_current_staff_user,
    get_settings,
    require_staff_admin,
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
    return StaffProfileResponse(staff_id=staff.staff_id, username=staff.username, role=staff.role)


@router.get("/kyc/queue", response_model=list[StaffKYCQueueItem])
def get_kyc_queue(
    state: Optional[str] = Query(default="MANUAL_REVIEW"),
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    db: Session = Depends(get_db),
    _staff: AuthenticatedStaff = Depends(get_current_staff_user),
) -> list[StaffKYCQueueItem]:
    return staff_service.list_kyc_queue(db, state_filter=state, limit=limit)


@router.get("/kyc/queue/stream")
async def stream_kyc_queue(
    state: Optional[str] = Query(default="MANUAL_REVIEW"),
    once: bool = Query(default=False),
    db: Session = Depends(get_db),
    _staff: AuthenticatedStaff = Depends(get_current_staff_user),
) -> StreamingResponse:
    """Server-Sent Events stream of KYC queue snapshots for live staff portal updates."""

    async def event_generator():
        last_sig: Optional[str] = None
        while True:
            items = staff_service.list_kyc_queue(db, state_filter=state, limit=50)
            payload = [i.model_dump(mode="json") for i in items]
            sig = json.dumps([(i["session_id"], i["state"], i["updated_at"]) for i in payload])
            if sig != last_sig:
                last_sig = sig
                yield f"event: queue_update\ndata: {json.dumps(payload)}\n\n"
            else:
                yield ": keepalive\n\n"
            if once:
                break
            await asyncio.sleep(2.0)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/kyc/sessions/{session_id}", response_model=StaffKYCSessionDetail)
def get_kyc_detail(
    session_id: str,
    db: Session = Depends(get_db),
    _staff: AuthenticatedStaff = Depends(get_current_staff_user),
) -> StaffKYCSessionDetail:
    return staff_service.get_kyc_session_detail(db, session_id)


@router.post("/kyc/sessions/{session_id}/decision", response_model=StaffDecisionResponse)
def decide_kyc(
    session_id: str,
    payload: StaffDecisionRequest,
    db: Session = Depends(get_db),
    staff: AuthenticatedStaff = Depends(get_current_staff_user),
    cfg: Settings = Depends(get_settings),
) -> StaffDecisionResponse:
    return staff_service.decide_kyc_session(
        db, session_id=session_id, staff_id=staff.staff_id, staff_role=staff.role, payload=payload, cfg=cfg
    )


@router.get("/audit/events", response_model=list[StaffAuditEventItem])
def get_staff_audit_events(
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    db: Session = Depends(get_db),
    _staff: AuthenticatedStaff = Depends(get_current_staff_user),
) -> list[StaffAuditEventItem]:
    return staff_service.list_audit_events(db, limit=limit)


@router.post("/users/{user_id}/unlock")
def unlock_user(
    user_id: str,
    db: Session = Depends(get_db),
    admin: AuthenticatedStaff = Depends(require_staff_admin),
) -> dict[str, str]:
    return staff_service.unlock_customer_account(db, user_id=user_id, staff_id=admin.staff_id)
