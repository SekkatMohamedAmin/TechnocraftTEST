"""Pydantic v2 schemas for simulated wallet & payment authorization."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class WalletResponse(BaseModel):
    currency: str
    balance: str
    status: str


class PaymentAuthorizeRequest(BaseModel):
    """Strict request schema rejecting client-forged payer/approval fields."""

    model_config = ConfigDict(extra="forbid")

    amount: Decimal
    currency: str = Field(..., min_length=3, max_length=8)
    recipient_reference: str = Field(..., min_length=2, max_length=128)
    verification_session_id: str = Field(..., min_length=1, max_length=64)

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: Decimal) -> Decimal:
        if not v.is_finite():
            raise ValueError("Amount must be finite.")
        if v <= Decimal("0"):
            raise ValueError("Amount must be strictly positive.")
        exp = v.as_tuple().exponent
        if isinstance(exp, int) and exp < -2:
            raise ValueError("Amount must not exceed 2 decimal places.")
        return v.quantize(Decimal("0.01"))

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        return v.upper()


class PaymentAuthorizeResponse(BaseModel):
    payment_id: str
    status: Literal["AUTHORIZED", "REJECTED"]
    reason: str
    amount: str
    currency: str
    recipient_reference: str
    authorized_at: Optional[datetime] = None
