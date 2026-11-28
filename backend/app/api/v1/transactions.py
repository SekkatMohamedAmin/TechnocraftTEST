"""Transaction security pipeline API (DEC-025): QR payments and transfers between users.

Flow: create intent -> face verification (challenge here, video at PUT /payments/verifications/{id}/video)
-> OTP if required -> confirm -> receipt.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_db
from app.schemas.biometric import PaymentVerificationChallengeResponse
from app.schemas.transaction import (
    ConfirmIntentRequest,
    CreateIntentRequest,
    IntentResponse,
    OtpIssueResponse,
    ReceiptResponse,
)
from app.security.deps import get_current_account_user, get_settings
from app.security.users import AuthenticatedUser
from app.services import transaction_service

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.post("/intents", response_model=IntentResponse, status_code=status.HTTP_201_CREATED)
def create_intent(
    payload: CreateIntentRequest,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(get_current_account_user),
    cfg: Settings = Depends(get_settings),
) -> IntentResponse:
    return transaction_service.create_intent(db, user.user_id, payload, cfg)


@router.get("/intents/{intent_id}", response_model=IntentResponse)
def get_intent(
    intent_id: str, db: Session = Depends(get_db), user: AuthenticatedUser = Depends(get_current_account_user)
) -> IntentResponse:
    return transaction_service.get_intent(db, intent_id, user.user_id)


@router.post("/intents/{intent_id}/cancel", response_model=IntentResponse)
def cancel_intent(
    intent_id: str, db: Session = Depends(get_db), user: AuthenticatedUser = Depends(get_current_account_user)
) -> IntentResponse:
    return transaction_service.cancel_intent(db, intent_id, user.user_id)


@router.post(
    "/intents/{intent_id}/face-verification",
    response_model=PaymentVerificationChallengeResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_face_verification(
    intent_id: str,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(get_current_account_user),
    cfg: Settings = Depends(get_settings),
) -> PaymentVerificationChallengeResponse:
    return transaction_service.start_face_verification(db, intent_id, user.user_id, cfg)


@router.post("/intents/{intent_id}/otp", response_model=OtpIssueResponse)
def issue_otp(
    intent_id: str,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(get_current_account_user),
    cfg: Settings = Depends(get_settings),
) -> OtpIssueResponse:
    return transaction_service.issue_otp(db, intent_id, user.user_id, cfg)


@router.post("/intents/{intent_id}/confirm", response_model=ReceiptResponse)
def confirm_intent(
    intent_id: str,
    payload: ConfirmIntentRequest,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(get_current_account_user),
    cfg: Settings = Depends(get_settings),
) -> ReceiptResponse:
    return transaction_service.confirm_intent(db, intent_id, user.user_id, payload, cfg)


@router.get("/{transaction_id}/receipt", response_model=ReceiptResponse)
def get_receipt(
    transaction_id: str, db: Session = Depends(get_db), user: AuthenticatedUser = Depends(get_current_account_user)
) -> ReceiptResponse:
    return transaction_service.get_receipt(db, transaction_id, user.user_id)
