"""KYC session management API v1 endpoints with JWT auth and ownership enforcement."""

from __future__ import annotations

from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, Header, Query, Request, WebSocket, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.ai.verification_adapter import VerificationAdapter
from app.api.v1.liveness_guidance import (
    evaluate_guidance_http,
    require_ws_account_user_id,
    stream_guidance_websocket,
)
from app.core.config import Settings
from app.db.session import get_db
from app.schemas.kyc import (
    CreateSessionRequest,
    KYCSessionResponse,
    LiveGuidanceResponse,
    LivenessChallengeResponse,
    SubmitCapturesRequest,
    SubmitDocumentsRequest,
    SubmitDossierRequest,
    SubmitDossierResponse,
)
from app.security.deps import get_current_user, get_settings
from app.security.users import AuthenticatedUser
from app.services import kyc_service
from app.services.media_storage import delete_media, normalize_content_type, store_media_stream, store_video_stream

router = APIRouter(prefix="/kyc", tags=["kyc"])


def get_verification_adapter(request: Request) -> VerificationAdapter:
    return request.app.state.verification_adapter


@router.post("/sessions", response_model=KYCSessionResponse, status_code=status.HTTP_201_CREATED)
def create_kyc_session(
    payload: CreateSessionRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> KYCSessionResponse:
    return kyc_service.create_session(db, payload, owner_user_id=current_user.user_id, cfg=cfg)


@router.get("/sessions/{session_id}", response_model=KYCSessionResponse)
def get_kyc_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> KYCSessionResponse:
    return kyc_service.get_session(db, session_id, actor_user_id=current_user.user_id, cfg=cfg)


@router.post("/sessions/{session_id}/documents", response_model=KYCSessionResponse)
def submit_kyc_documents(
    session_id: str,
    payload: SubmitDocumentsRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> KYCSessionResponse:
    return kyc_service.submit_documents(db, session_id, actor_user_id=current_user.user_id, payload=payload, cfg=cfg)


@router.post("/sessions/{session_id}/captures", response_model=KYCSessionResponse)
def submit_kyc_captures(
    session_id: str,
    payload: SubmitCapturesRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> KYCSessionResponse:
    return kyc_service.submit_captures(db, session_id, actor_user_id=current_user.user_id, payload=payload, cfg=cfg)


@router.post(
    "/sessions/{session_id}/liveness/challenge",
    response_model=LivenessChallengeResponse,
    status_code=status.HTTP_201_CREATED,
)
def issue_kyc_liveness_challenge(
    session_id: str,
    applicant_ref: Annotated[Optional[str], Query(max_length=128)] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> LivenessChallengeResponse:
    """Issue a server-random head-turn challenge (weak liveness; NOT presentation-attack detection)."""
    return kyc_service.issue_liveness_challenge(
        db, session_id, actor_user_id=current_user.user_id, cfg=cfg, applicant_ref=applicant_ref
    )


@router.put(
    "/sessions/{session_id}/liveness/video",
    response_model=KYCSessionResponse,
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
async def upload_kyc_liveness_video(
    session_id: str,
    request: Request,
    challenge_id: Annotated[str, Query(min_length=8, max_length=64, pattern=r"^lch_[a-f0-9]{32}$")],
    content_type: Annotated[str | None, Header()] = None,
    content_length: Annotated[int | None, Header(ge=0)] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> KYCSessionResponse:
    """Upload the raw video answering the current challenge (request body = video bytes)."""
    actor = current_user.user_id
    # Ownership, state and challenge validity are checked before any bytes are stored.
    await run_in_threadpool(
        kyc_service.check_liveness_upload_allowed, db, session_id, actor, challenge_id, cfg
    )
    media = await store_video_stream(
        request.stream(),
        storage_root=cfg.biometric_storage_dir,
        session_id=session_id,
        content_type=normalize_content_type(content_type),
        max_bytes=cfg.max_liveness_video_bytes,
        declared_length=content_length,
    )
    try:
        return await run_in_threadpool(
            kyc_service.attach_liveness_video, db, session_id, actor, challenge_id, media, cfg
        )
    except BaseException:
        delete_media(media.path)
        raise


@router.put(
    "/sessions/{session_id}/documents/{side}",
    response_model=KYCSessionResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {ct: {"schema": {"type": "string", "format": "binary"}} for ct in ("image/jpeg", "image/png")},
        }
    },
)
async def upload_kyc_document_image(
    session_id: str,
    side: Literal["front", "back"],
    request: Request,
    document_type: Annotated[Literal["national_id", "passport"], Query()],
    content_type: Annotated[str | None, Header()] = None,
    content_length: Annotated[int | None, Header(ge=0)] = None,
    db: Session = Depends(get_db),
    adapter: VerificationAdapter = Depends(get_verification_adapter),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> KYCSessionResponse:
    """Upload one ID document side as raw image bytes (DEC-017)."""
    actor = current_user.user_id
    await run_in_threadpool(
        kyc_service.check_document_upload_allowed, db, session_id, actor, side, document_type, cfg
    )
    media = await store_media_stream(
        request.stream(),
        kind="image",
        storage_root=cfg.biometric_storage_dir,
        owner_id=session_id,
        content_type=normalize_content_type(content_type),
        max_bytes=cfg.max_document_image_bytes,
        declared_length=content_length,
    )
    try:
        return await run_in_threadpool(
            kyc_service.attach_document_image, db, session_id, actor, side, document_type, media, cfg, adapter
        )
    except BaseException:
        delete_media(media.path)
        raise


@router.post("/sessions/{session_id}/biometric/verify", response_model=KYCSessionResponse)
def verify_kyc_biometrics(
    session_id: str,
    db: Session = Depends(get_db),
    adapter: VerificationAdapter = Depends(get_verification_adapter),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> KYCSessionResponse:
    return kyc_service.verify_biometrics(
        db, session_id, actor_user_id=current_user.user_id, adapter=adapter, cfg=cfg
    )


@router.post("/sessions/{session_id}/submit", response_model=SubmitDossierResponse)
def submit_kyc_dossier(
    session_id: str,
    payload: SubmitDossierRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> SubmitDossierResponse:
    return kyc_service.submit_dossier(db, session_id, actor_user_id=current_user.user_id, payload=payload, cfg=cfg)


@router.post("/sessions/{session_id}/liveness/guide", response_model=LiveGuidanceResponse)
async def guide_kyc_liveness_frame(
    session_id: str,
    request: Request,
    target_step: str = Query(default="CENTER"),
    db: Session = Depends(get_db),
    adapter: VerificationAdapter = Depends(get_verification_adapter),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> LiveGuidanceResponse:
    """Evaluate one preview frame for real-time UX coaching (does not verify liveness)."""
    await run_in_threadpool(kyc_service.get_session, db, session_id, current_user.user_id, cfg)
    return await evaluate_guidance_http(request, target_step, adapter)


@router.websocket("/sessions/{session_id}/liveness/guide")
async def guide_kyc_liveness_ws(
    websocket: WebSocket,
    session_id: str,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> None:
    """WebSocket stream for real-time AI head-turn guidance (UX coaching only)."""
    cfg: Settings = websocket.app.state.settings
    user_id = await require_ws_account_user_id(websocket, token, cfg)
    if user_id is None:
        return
    try:
        await run_in_threadpool(kyc_service.get_session, db, session_id, user_id, cfg)
    except Exception:
        await websocket.close(code=4403)
        return
    await stream_guidance_websocket(websocket)
