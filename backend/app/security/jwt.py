"""JWT creation and validation using PyJWT (HS256, short-lived tokens)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from jwt import InvalidTokenError

from app.core.config import Settings, settings as default_settings

_ISSUER = "bea-kyc-backend"


class TokenValidationError(Exception):
    """Raised when a bearer token is missing, malformed, invalid, or expired."""


def create_access_token(
    user_id: str,
    cfg: Settings = default_settings,
    expires_delta: timedelta | None = None,
    token_use: str = "access",
) -> tuple[str, int]:
    """Create a signed short-lived JWT access token and return (token, expires_in_seconds)."""
    now = datetime.now(timezone.utc)
    delta = expires_delta if expires_delta is not None else timedelta(minutes=cfg.jwt_access_token_expire_minutes)
    exp = now + delta
    payload: dict[str, Any] = {
        "sub": user_id,
        "iss": _ISSUER,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "token_use": token_use,
    }
    token = jwt.encode(payload, cfg.resolve_jwt_secret(), algorithm=cfg.jwt_algorithm)
    return token, max(0, int(delta.total_seconds()))


def create_onboarding_token(
    onboarding_id: str,
    cfg: Settings = default_settings,
) -> tuple[str, int]:
    """Create an anonymous session-scoped JWT for KYC onboarding only (DEC-020)."""
    return create_access_token(
        onboarding_id,
        cfg=cfg,
        expires_delta=timedelta(minutes=cfg.kyc_session_ttl_minutes),
        token_use="onboarding",
    )


def decode_access_token_claims(token: str, cfg: Settings = default_settings) -> tuple[str, str]:
    """Validate JWT signature, issuer, expiration, and subject; return (user_id, token_use)."""
    if not token or not token.strip():
        raise TokenValidationError("Empty bearer token.")
    try:
        payload = jwt.decode(
            token,
            cfg.resolve_jwt_secret(),
            algorithms=[cfg.jwt_algorithm],
            issuer=_ISSUER,
            options={"require": ["sub", "exp", "iat", "iss"]},
        )
    except (InvalidTokenError, RuntimeError) as exc:
        raise TokenValidationError("Invalid or expired authentication token.") from exc

    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise TokenValidationError("Token subject is missing.")
    token_use = payload.get("token_use", "access")
    if token_use not in ("access", "onboarding", "staff"):
        raise TokenValidationError("Invalid token_use claim.")
    return sub, str(token_use)


def decode_access_token(token: str, cfg: Settings = default_settings) -> str:
    """Validate JWT and return user_id."""
    user_id, _ = decode_access_token_claims(token, cfg=cfg)
    return user_id
