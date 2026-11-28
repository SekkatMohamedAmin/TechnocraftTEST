"""FastAPI authentication dependencies."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.db.session import get_db
from app.models.staff_user import StaffUser
from app.security.jwt import TokenValidationError, decode_access_token_claims
from app.security.users import AuthenticatedUser

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedStaff:
    staff_id: str
    username: str
    role: str
    department: str = "KYC_OPERATIONS"
    wilaya_scope: str = "ALL"
    clearance_level: int = 2
    permissions: tuple[str, ...] = ()

    def has_permission(self, permission: str) -> bool:
        return self.role == "ADMIN" or permission in self.permissions


def get_settings(request: Request) -> Settings:
    return getattr(request.app.state, "settings", default_settings)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    cfg: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """Extract and validate Bearer JWT; return AuthenticatedUser or raise HTTP 401/403."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id, token_use = decode_access_token_claims(credentials.credentials, cfg=cfg)
    except TokenValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if token_use == "staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff tokens cannot access customer endpoints.",
        )

    return AuthenticatedUser(user_id=user_id, token_use=token_use)


def get_current_account_user(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    """Require a full account access token (rejects anonymous onboarding tokens)."""
    if current_user.token_use != "access":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Onboarding token cannot access customer account endpoints.",
        )
    return current_user


def get_current_staff_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
) -> AuthenticatedStaff:
    """Require a valid staff JWT (`token_use == 'staff'`) for an active StaffUser."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        staff_id, token_use = decode_access_token_claims(credentials.credentials, cfg=cfg)
    except TokenValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if token_use != "staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff authentication required.",
        )
    staff = db.get(StaffUser, staff_id)
    if staff is None or not staff.active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Staff account is inactive or missing.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return AuthenticatedStaff(
        staff_id=staff.id,
        username=staff.username,
        role=staff.role,
        department=staff.department,
        wilaya_scope=staff.wilaya_scope,
        clearance_level=staff.clearance_level,
        permissions=tuple(staff.effective_permissions()),
    )


def require_staff_admin(
    staff: AuthenticatedStaff = Depends(get_current_staff_user),
) -> AuthenticatedStaff:
    if staff.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="ADMIN role required.",
        )
    return staff


def require_staff_permission(permission: str, min_clearance: int = 1):
    """ABAC policy guard checking permission capability and minimum clearance level."""

    def _guard(staff: AuthenticatedStaff = Depends(get_current_staff_user)) -> AuthenticatedStaff:
        if not staff.has_permission(permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required ABAC permission: {permission}.",
            )
        if staff.clearance_level < min_clearance and staff.role != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Minimum clearance level {min_clearance} required.",
            )
        return staff

    return _guard
