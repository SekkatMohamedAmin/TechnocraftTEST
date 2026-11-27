"""Development-only authentication endpoint.

WARNING: This endpoint is strictly for local development and automated testing.
It must NEVER be enabled in production (`BEA_APP_ENV=production` or
`BEA_DEV_AUTH_ENABLED=false`).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from backend.app.core.config import Settings
from backend.app.schemas.auth import DevLoginRequest, TokenResponse
from backend.app.security.deps import get_settings
from backend.app.security.jwt import create_access_token
from backend.app.security.users import DevUserDirectory, UserDirectory

router = APIRouter(prefix="/auth", tags=["auth"])


def get_user_directory(request: Request) -> UserDirectory:
    return getattr(request.app.state, "user_directory", DevUserDirectory())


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
