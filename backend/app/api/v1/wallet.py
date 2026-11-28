"""Simulated wallet API v1: balance, transaction history and the personal receive QR (DEC-025)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import BackendError
from app.db.session import get_db
from app.schemas.transaction import ReceiveQrResponse, WalletTransactionsResponse, _validate_amount
from app.schemas.wallet import WalletResponse
from app.security.deps import get_current_account_user, get_settings
from app.security.users import AuthenticatedUser
from app.services import transaction_service
from app.services.wallet_service import get_wallet_view

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.get("", response_model=WalletResponse)
def get_my_wallet(
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
    cfg: Settings = Depends(get_settings),
) -> WalletResponse:
    return get_wallet_view(db, owner_user_id=current_user.user_id, cfg=cfg)


@router.get("/transactions", response_model=WalletTransactionsResponse)
def get_my_transactions(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
) -> WalletTransactionsResponse:
    """Debits and credits on the caller's wallet, newest first, with the balance after each line."""
    return transaction_service.list_wallet_transactions(db, current_user.user_id, limit=limit)


@router.get("/qr", response_model=ReceiveQrResponse)
def get_my_receive_qr(
    amount: Annotated[Optional[str], Query(max_length=16)] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_account_user),
    cfg: Settings = Depends(get_settings),
) -> ReceiveQrResponse:
    """Short-lived, bank-signed QR that lets another customer send money to the caller."""
    value: Optional[Decimal] = None
    if amount is not None:
        try:
            value = _validate_amount(Decimal(amount))
        except (InvalidOperation, ValueError) as exc:
            raise BackendError("INVALID_AMOUNT", "Enter a valid amount.", 422) from exc
    return transaction_service.receive_qr(db, current_user.user_id, value, cfg)
