"""Simulated wallet service (Decimal-safe, server-derived ownership)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, settings as default_settings
from backend.app.models.wallet import Wallet
from backend.app.schemas.wallet import WalletResponse


def get_or_create_wallet(
    db: Session,
    owner_user_id: str,
    cfg: Settings = default_settings,
) -> Wallet:
    """Return the authenticated user's single simulated wallet, creating it if absent."""
    wallet = db.scalar(select(Wallet).where(Wallet.owner_user_id == owner_user_id))
    if wallet is not None:
        return wallet

    wallet = Wallet(
        id=f"wal_{uuid.uuid4().hex[:12]}",
        owner_user_id=owner_user_id,
        currency=cfg.supported_currency,
        balance=Decimal(cfg.default_simulated_wallet_balance).quantize(Decimal("0.01")),
        status="ACTIVE",
    )
    db.add(wallet)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        wallet = db.scalar(select(Wallet).where(Wallet.owner_user_id == owner_user_id))
        assert wallet is not None
        return wallet
    db.refresh(wallet)
    return wallet


def get_wallet_view(db: Session, owner_user_id: str, cfg: Settings = default_settings) -> WalletResponse:
    wallet = get_or_create_wallet(db, owner_user_id, cfg=cfg)
    return WalletResponse(
        currency=wallet.currency,
        balance=f"{Decimal(wallet.balance):.2f}",
        status=wallet.status,
    )
