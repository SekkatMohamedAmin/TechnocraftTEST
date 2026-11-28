"""Simulated wallet API v1 endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_db
from app.schemas.wallet import WalletResponse
from app.security.deps import get_current_account_user, get_settings
from app.security.users import AuthenticatedUser
from app.services.wallet_service import get_wallet_view

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.get("", response_model=WalletResponse)
def get_my_wallet(
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
    cfg: Settings = Depends(get_settings),
) -> WalletResponse:
    return get_wallet_view(db, owner_user_id=current_user.user_id, cfg=cfg)
