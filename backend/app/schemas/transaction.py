"""Schemas for the transaction security pipeline (DEC-022)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Factor = Literal["FACE_VERIFICATION", "OTP"]


def _validate_amount(v: Optional[Decimal]) -> Optional[Decimal]:
    if v is None:
        return v
    if not v.is_finite() or v <= Decimal("0"):
        raise ValueError("Amount must be a positive number.")
    if v > Decimal("1000000000"):
        raise ValueError("Amount exceeds the maximum of 1,000,000,000.")
    exp = v.as_tuple().exponent
    if isinstance(exp, int) and exp < -2:
        raise ValueError("Amount must not exceed 2 decimal places.")
    return v.quantize(Decimal("0.01"))


class CreateIntentRequest(BaseModel):
    """What the user wants to do. The server resolves the counterparty and prices the risk."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["QR_PAYMENT", "TRANSFER"]
    qr_payload: Optional[str] = Field(default=None, min_length=10, max_length=512)
    recipient_phone: Optional[str] = Field(default=None, min_length=9, max_length=20)
    amount: Optional[Decimal] = None
    note: Optional[str] = Field(default=None, max_length=140)

    @field_validator("amount")
    @classmethod
    def _amount(cls, v: Optional[Decimal]) -> Optional[Decimal]:
        return _validate_amount(v)

    @model_validator(mode="after")
    def _one_counterparty(self) -> "CreateIntentRequest":
        if self.type == "QR_PAYMENT" and (self.qr_payload is None or self.recipient_phone is not None):
            raise ValueError("QR_PAYMENT needs qr_payload only.")
        if self.type == "TRANSFER" and (self.qr_payload is None) == (self.recipient_phone is None):
            raise ValueError("TRANSFER needs exactly one of recipient_phone or qr_payload.")
        return self


class Counterparty(BaseModel):
    kind: Literal["MERCHANT", "USER"]
    display_name: str
    reference: Optional[str] = None  # masked phone or merchant city
    verified_by_bank: bool  # true: resolved from a bank-signed QR or the bank's customer directory


class IntentResponse(BaseModel):
    intent_id: str
    type: Literal["QR_PAYMENT", "TRANSFER"]
    status: Literal["PENDING", "COMPLETED", "REJECTED", "CANCELLED"]
    amount: str
    currency: str
    counterparty: Counterparty
    note: Optional[str] = None
    required_factors: list[Factor]
    completed_factors: list[Factor]
    risk_flags: list[str]
    expires_at: datetime
    failure_reason: Optional[str] = None
    transaction_id: Optional[str] = None


class OtpIssueResponse(BaseModel):
    intent_id: str
    expires_at: datetime
    attempts_remaining: int
    delivery: Literal["SIMULATED_DEV_CHANNEL"]
    # Only in development/demo: there is no SMS gateway. Production refuses with OTP_DELIVERY_UNAVAILABLE.
    dev_code: Optional[str] = None


class ConfirmIntentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verification_id: str = Field(..., min_length=5, max_length=64)
    otp: Optional[str] = Field(default=None, pattern=r"^\d{6}$")


class CheckSummary(BaseModel):
    status: str
    method: Optional[str] = None


class SecuritySummary(BaseModel):
    """What protected this transaction. Statuses only: raw biometric scores are never returned."""

    factors: list[str]
    verification_id: str
    verified_at: Optional[datetime] = None
    liveness: CheckSummary
    face_match: CheckSummary
    anti_spoofing: CheckSummary
    otp_verified: bool


class ReceiptResponse(BaseModel):
    transaction_id: str
    reference: str
    type: Literal["QR_PAYMENT", "TRANSFER"]
    status: str
    direction: Literal["DEBIT", "CREDIT"]
    amount: str
    currency: str
    payer_display: str
    payee_display: str
    note: Optional[str] = None
    created_at: datetime
    balance_after: Optional[str] = None
    security: Optional[SecuritySummary] = None  # payer only


class WalletTransactionItem(BaseModel):
    transaction_id: str
    reference: str
    type: Literal["QR_PAYMENT", "TRANSFER"]
    direction: Literal["DEBIT", "CREDIT"]
    amount: str
    currency: str
    counterparty_display: str
    note: Optional[str] = None
    created_at: datetime
    balance_after: str


class WalletTransactionsResponse(BaseModel):
    items: list[WalletTransactionItem]


class ReceiveQrResponse(BaseModel):
    qr_payload: str
    expires_at: Optional[datetime] = None
    display_name: str
    phone_masked: Optional[str] = None
    amount: Optional[str] = None
    currency: str
