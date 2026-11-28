"""Simulated payment API v1: authorization, biometric step-up verification, and history."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, WebSocket, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.ai.verification_adapter import VerificationAdapter
from app.api.v1.kyc import get_verification_adapter
from app.api.v1.liveness_guidance import evaluate_guidance_http, require_ws_account_user_id, stream_guidance_websocket
from app.core.config import Settings
from app.db.session import get_db
from app.schemas.biometric import PaymentVerificationChallengeResponse, PaymentVerificationResultResponse
from app.schemas.kyc import LiveGuidanceResponse
from app.schemas.wallet import (
    PaymentAuthorizeRequest,
    PaymentAuthorizeResponse,
    PaymentHistoryResponse,
    PaymentVerificationCreateRequest,
)
from app.security.deps import get_current_account_user, get_settings
from app.security.users import AuthenticatedUser
from app.services import step_up_service
from app.services.media_storage import delete_media, normalize_content_type, store_media_stream
from app.services.payment_policy import PaymentAuthorizationPolicy
from app.services.payment_service import authorize_payment, list_payments

router = APIRouter(prefix="/payments", tags=["payments"])


def get_payment_policy(request: Request) -> PaymentAuthorizationPolicy:
    return request.app.state.payment_policy


@router.get("", response_model=PaymentHistoryResponse)
def list_my_payments(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
) -> PaymentHistoryResponse:
    return list_payments(db, current_user.user_id, limit=limit)


@router.post("/authorize", response_model=PaymentAuthorizeResponse)
def authorize_my_payment(
    payload: PaymentAuthorizeRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
    policy: PaymentAuthorizationPolicy = Depends(get_payment_policy),
    cfg: Settings = Depends(get_settings),
) -> PaymentAuthorizeResponse:
    return authorize_payment(
        db=db,
        actor_user_id=current_user.user_id,
        payload=payload,
        policy=policy,
        cfg=cfg,
    )


@router.post(
    "/verifications",
    response_model=PaymentVerificationChallengeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_payment_verification(
    payload: PaymentVerificationCreateRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
    cfg: Settings = Depends(get_settings),
) -> PaymentVerificationChallengeResponse:
    """Issue a head-turn challenge bound to one payment intent (DEC-017)."""
    return step_up_service.create_verification(db, current_user.user_id, payload, cfg=cfg)


@router.put(
    "/verifications/{verification_id}/video",
    response_model=PaymentVerificationResultResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                ct: {"schema": {"type": "string", "format": "binary"}}
                for ct in ("video/mp4", "video/quicktime", "video/webm", "video/x-msvideo")
            },
        }
    },
)
async def upload_payment_verification_video(
    verification_id: str,
    request: Request,
    content_type: Annotated[str | None, Header()] = None,
    content_length: Annotated[int | None, Header(ge=0)] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
    cfg: Settings = Depends(get_settings),
    adapter: object = Depends(get_verification_adapter),
) -> PaymentVerificationResultResponse:
    """Upload the raw challenge video; the step-up is evaluated synchronously."""
    actor = current_user.user_id
    await run_in_threadpool(step_up_service.check_video_upload_allowed, db, verification_id, actor)
    media = await store_media_stream(
        request.stream(),
        kind="video",
        storage_root=cfg.biometric_storage_dir,
        owner_id=verification_id,
        content_type=normalize_content_type(content_type),
        max_bytes=cfg.max_liveness_video_bytes,
        declared_length=content_length,
    )
    try:
        return await run_in_threadpool(
            step_up_service.run_verification, db, verification_id, actor, media, adapter, cfg
        )
    finally:
        delete_media(media.path)


@router.post("/verifications/{verification_id}/guide", response_model=LiveGuidanceResponse)
async def guide_payment_verification_frame(
    verification_id: str,
    request: Request,
    target_step: str = Query(default="CENTER"),
    db: Session = Depends(get_db),
    adapter: VerificationAdapter = Depends(get_verification_adapter),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
) -> LiveGuidanceResponse:
    """Evaluate one preview frame for real-time step-up UX coaching (does not verify payment)."""
    await run_in_threadpool(step_up_service.check_video_upload_allowed, db, verification_id, current_user.user_id)
    return await evaluate_guidance_http(request, target_step, adapter)


@router.websocket("/verifications/{verification_id}/guide")
async def guide_payment_verification_ws(
    websocket: WebSocket,
    verification_id: str,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> None:
    """WebSocket stream for real-time AI head-turn guidance during payment step-up."""
    cfg: Settings = websocket.app.state.settings
    user_id = await require_ws_account_user_id(websocket, token, cfg)
    if user_id is None:
        return
    try:
        await run_in_threadpool(step_up_service.check_video_upload_allowed, db, verification_id, user_id)
    except Exception:
        await websocket.close(code=4403)
        return
    await stream_guidance_websocket(websocket)
