"""Simulated wallet API v1 endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.db.session import get_db
from backend.app.schemas.wallet import WalletResponse
from backend.app.security.deps import get_current_user, get_settings
from backend.app.security.users import AuthenticatedUser
from backend.app.services.wallet_service import get_wallet_view

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.get("", response_model=WalletResponse)
def get_my_wallet(
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> WalletResponse:
    return get_wallet_view(db, owner_user_id=current_user.user_id, cfg=cfg)
