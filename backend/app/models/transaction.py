"""Transaction security pipeline models (DEC-022): merchants, intents, transactions, ledger.

A *transaction intent* is created and priced by the server (counterparty resolved from a signed QR or a
phone number, risk evaluated, required factors fixed). The biometric step-up is bound to the intent id,
so the verified operation is exactly the one executed. Executed transactions are double-entry: one DEBIT
ledger line on the payer wallet and one CREDIT line on the payee wallet, written atomically.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Optional

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TransactionType(str, Enum):
    QR_PAYMENT = "QR_PAYMENT"
    TRANSFER = "TRANSFER"


class CounterpartyKind(str, Enum):
    MERCHANT = "MERCHANT"
    USER = "USER"


class IntentStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class Merchant(Base):
    """Registered merchant. Its wallet row uses the merchant id as `owner_user_id`."""

    __tablename__ = "merchants"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    city: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class TransactionIntent(Base):
    __tablename__ = "transaction_intents"
    __table_args__ = (CheckConstraint("amount > 0", name="ck_intents_positive_amount"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    counterparty_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    counterparty_id: Mapped[str] = mapped_column(String(64), nullable=False)
    counterparty_display: Mapped[str] = mapped_column(String(100), nullable=False)
    counterparty_reference: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # masked phone / city
    note: Mapped[Optional[str]] = mapped_column(String(140), nullable=True)
    required_factors: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    risk_flags: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=IntentStatus.PENDING.value)
    failure_reason: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    otp_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    otp_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    otp_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    otp_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    transaction_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Transaction(Base):
    """An executed money movement. Immutable once written."""

    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    intent_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    payer_user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    payee_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    payee_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    payee_display: Mapped[str] = mapped_column(String(100), nullable=False)
    payer_display: Mapped[str] = mapped_column(String(100), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(String(140), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="COMPLETED")
    verification_id: Mapped[str] = mapped_column(String(64), nullable=False)
    security: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)  # factors + verification summary
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    transaction_id: Mapped[str] = mapped_column(String(64), ForeignKey("transactions.id"), nullable=False, index=True)
    wallet_id: Mapped[str] = mapped_column(String(64), ForeignKey("wallets.id"), nullable=False, index=True)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)  # DEBIT | CREDIT
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    balance_after: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
