"""Authentication endpoints: anonymous onboarding, biometric head-turn login, profile, and dev-login."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, WebSocket, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.ai.verification_adapter import VerificationAdapter
from app.api.v1.kyc import get_verification_adapter
from app.api.v1.liveness_guidance import evaluate_guidance_http, stream_guidance_websocket
from app.core.config import Settings
from app.db.session import get_db
from app.schemas.auth import (
    DevLoginRequest,
    LoginChallengeRequest,
    LoginChallengeResponse,
    LoginVerifyRequest,
    LoginVideoUploadResponse,
    OnboardingTokenResponse,
    TokenResponse,
    UserProfileResponse,
)
from app.schemas.kyc import LiveGuidanceResponse
from app.security.deps import get_current_account_user, get_settings
from app.security.jwt import create_access_token, create_onboarding_token
from app.security.users import AuthenticatedUser, DevUserDirectory, UserDirectory
from app.services import auth_service
from app.services.media_storage import delete_media, normalize_content_type, store_media_stream

router = APIRouter(prefix="/auth", tags=["auth"])


def get_user_directory(request: Request) -> UserDirectory:
    return getattr(request.app.state, "user_directory", DevUserDirectory())


@router.post("/onboarding-session", response_model=OnboardingTokenResponse, status_code=status.HTTP_201_CREATED)
def create_onboarding_session_token(
    cfg: Settings = Depends(get_settings),
) -> OnboardingTokenResponse:
    """Issue a short-lived anonymous JWT scoped strictly to KYC onboarding (DEC-020)."""
    onboarding_id = f"onb_{uuid.uuid4().hex[:12]}"
    token, expires_in = create_onboarding_token(onboarding_id, cfg=cfg)
    return OnboardingTokenResponse(access_token=token, expires_in=expires_in, onboarding_id=onboarding_id)


@router.post("/login/challenge", response_model=LoginChallengeResponse)
def request_biometric_login_challenge(
    payload: LoginChallengeRequest,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
) -> LoginChallengeResponse:
    """Issue a server-random head-turn challenge for an enrolled customer (no app PIN, DEC-020)."""
    return auth_service.issue_login_challenge(db, payload.identifier, cfg=cfg)


@router.put(
    "/login/{login_verification_id}/video",
    response_model=LoginVideoUploadResponse,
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
async def upload_biometric_login_video(
    login_verification_id: str,
    request: Request,
    content_type: Annotated[str | None, Header()] = None,
    content_length: Annotated[int | None, Header(ge=0)] = None,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
) -> LoginVideoUploadResponse:
    """Stream and bind the raw head-turn video for a pending biometric login challenge."""
    await run_in_threadpool(auth_service.assert_login_ready_for_upload, db, login_verification_id, cfg)
    media = await store_media_stream(
        request.stream(),
        kind="video",
        storage_root=cfg.biometric_storage_dir,
        owner_id=login_verification_id,
        content_type=normalize_content_type(content_type),
        max_bytes=cfg.max_liveness_video_bytes,
        declared_length=content_length,
    )
    try:
        return await run_in_threadpool(auth_service.attach_login_video, db, login_verification_id, media, cfg)
    except Exception:
        delete_media(media.path)
        raise


@router.post("/login/{login_verification_id}/guide", response_model=LiveGuidanceResponse)
async def guide_biometric_login_frame(
    login_verification_id: str,
    request: Request,
    target_step: str = Query(default="CENTER"),
    db: Session = Depends(get_db),
    adapter: VerificationAdapter = Depends(get_verification_adapter),
    cfg: Settings = Depends(get_settings),
) -> LiveGuidanceResponse:
    """Evaluate one preview frame for real-time biometric login UX coaching (never issues tokens)."""
    await run_in_threadpool(auth_service.assert_login_ready_for_upload, db, login_verification_id, cfg)
    return await evaluate_guidance_http(request, target_step, adapter)


@router.websocket("/login/{login_verification_id}/guide")
async def guide_biometric_login_ws(
    websocket: WebSocket,
    login_verification_id: str,
    db: Session = Depends(get_db),
) -> None:
    """WebSocket stream for real-time AI head-turn guidance during biometric login."""
    cfg: Settings = websocket.app.state.settings
    try:
        await run_in_threadpool(auth_service.assert_login_ready_for_upload, db, login_verification_id, cfg)
    except Exception:
        await websocket.close(code=4403)
        return
    await stream_guidance_websocket(websocket)


@router.post("/login/verify", response_model=TokenResponse)
def verify_biometric_login(
    payload: LoginVerifyRequest,
    db: Session = Depends(get_db),
    adapter: object = Depends(get_verification_adapter),
    cfg: Settings = Depends(get_settings),
) -> TokenResponse:
    """Verify the uploaded challenge video against the user's enrolled SFace template and issue a JWT."""
    return auth_service.verify_login_challenge(db, payload.login_verification_id, adapter=adapter, cfg=cfg)


@router.get("/me", response_model=UserProfileResponse)
def get_my_profile(
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
) -> UserProfileResponse:
    return auth_service.get_user_profile(db, current_user.user_id)


@router.post("/dev-login", response_model=TokenResponse)
def dev_login(
    payload: DevLoginRequest,
    cfg: Settings = Depends(get_settings),
    users: UserDirectory = Depends(get_user_directory),
) -> TokenResponse:
    if not cfg.dev_auth_enabled or cfg.app_env.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Development authentication is disabled.",
        )

    user = users.get_user(payload.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unknown development user.",
        )

    token, expires_in = create_access_token(user.user_id, cfg=cfg)
    return TokenResponse(access_token=token, expires_in=expires_in, user_id=user.user_id)
