"""JWT creation and validation using PyJWT (HS256, short-lived tokens)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from jwt import InvalidTokenError

from backend.app.core.config import Settings, settings as default_settings

_ISSUER = "bea-kyc-backend"


class TokenValidationError(Exception):
    """Raised when a bearer token is missing, malformed, invalid, or expired."""


def create_access_token(
    user_id: str,
    cfg: Settings = default_settings,
    expires_delta: timedelta | None = None,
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
    }
    token = jwt.encode(payload, cfg.resolve_jwt_secret(), algorithm=cfg.jwt_algorithm)
    return token, max(0, int(delta.total_seconds()))


def decode_access_token(token: str, cfg: Settings = default_settings) -> str:
    """Validate JWT signature, issuer, expiration, and subject; return user_id."""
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
    return sub
