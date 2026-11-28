"""Biometric enrollment status API v1 (DEC-017)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.biometric import EnrollmentStatusResponse
from app.security.deps import get_current_account_user
from app.security.users import AuthenticatedUser
from app.services import step_up_service

router = APIRouter(prefix="/biometric", tags=["biometric"])


@router.get("/enrollment", response_model=EnrollmentStatusResponse)
def get_my_enrollment(
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
) -> EnrollmentStatusResponse:
    """Whether the caller has an active enrolled face template (the template itself is never returned)."""
    return step_up_service.get_enrollment_status(db, current_user.user_id)
