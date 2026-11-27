"""Simulated payment authorization API v1 endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.db.session import get_db
from backend.app.schemas.wallet import PaymentAuthorizeRequest, PaymentAuthorizeResponse
from backend.app.security.deps import get_current_user, get_settings
from backend.app.security.users import AuthenticatedUser
from backend.app.services.payment_policy import PaymentAuthorizationPolicy
from backend.app.services.payment_service import authorize_payment

router = APIRouter(prefix="/payments", tags=["payments"])


def get_payment_policy(request: Request) -> PaymentAuthorizationPolicy:
    return request.app.state.payment_policy


@router.post("/authorize", response_model=PaymentAuthorizeResponse)
def authorize_my_payment(
    payload: PaymentAuthorizeRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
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
