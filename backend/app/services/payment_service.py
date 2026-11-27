"""Atomic simulated payment authorization service with double-spend protection."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.core.errors import BackendError
from app.models.kyc_session import KYCSession
from app.models.payment import Payment, PaymentStatus
from app.models.wallet import Wallet
from app.schemas.wallet import (
    PaymentAuthorizeRequest,
    PaymentAuthorizeResponse,
    PaymentHistoryItem,
    PaymentHistoryResponse,
)
from app.services.audit_service import record_audit_event
from app.models.payment_verification import PaymentVerification
from app.services.payment_policy import PaymentAuthorizationPolicy, PolicyDecision, evaluate_step_up
from app.services.step_up_service import STEP_UP_ID_PREFIX
from app.services.wallet_service import get_or_create_wallet


def authorize_payment(
    db: Session,
    actor_user_id: str,
    payload: PaymentAuthorizeRequest,
    policy: PaymentAuthorizationPolicy,
    cfg: Settings = default_settings,
) -> PaymentAuthorizeResponse:
    """Validate biometric policy, check & debit balance atomically, and record audit trail."""
    if payload.currency != cfg.supported_currency:
        record_audit_event(
            db,
            session_id=None,
            event_type="PAYMENT_AUTHORIZATION_REJECTED",
            actor_user_id=actor_user_id,
            resource_type="payment",
            details={"reason": "UNSUPPORTED_CURRENCY", "currency": payload.currency},
        )
        db.commit()
        raise BackendError("UNSUPPORTED_CURRENCY", f"Currency '{payload.currency}' is not supported.", 422)

    wallet = get_or_create_wallet(db, actor_user_id, cfg=cfg)
    amount = payload.amount.quantize(Decimal("0.01"))
    payment_id = f"pay_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)

    record_audit_event(
        db,
        session_id=None,
        event_type="PAYMENT_AUTHORIZATION_REQUESTED",
        actor_user_id=actor_user_id,
        resource_type="payment",
        resource_id=payment_id,
        details={"amount": f"{amount:.2f}", "currency": payload.currency, "recipient": payload.recipient_reference},
    )

    is_step_up = payload.verification_session_id.startswith(STEP_UP_ID_PREFIX)
    session: KYCSession | None = None
    step_up: PaymentVerification | None = None
    if is_step_up:
        step_up = db.get(PaymentVerification, payload.verification_session_id)
        decision = evaluate_step_up(
            actor_user_id=actor_user_id,
            verification=step_up,
            amount=amount,
            currency=payload.currency,
            recipient_reference=payload.recipient_reference,
            cfg=cfg,
        )
    elif not cfg.allow_kyc_session_payments:
        decision = PolicyDecision(False, "STEP_UP_REQUIRED", 409, "PAYMENT_BIOMETRIC_BLOCKED")
    else:
        session = db.get(KYCSession, payload.verification_session_id)
        decision = policy.evaluate(actor_user_id=actor_user_id, session=session, cfg=cfg)

    if not decision.authorized:
        # Persist rejected payment attempt only if session exists (or record audit event safely)
        payment = Payment(
            id=payment_id,
            payer_user_id=actor_user_id,
            wallet_id=wallet.id,
            amount=amount,
            currency=payload.currency,
            recipient_reference=payload.recipient_reference,
            status=PaymentStatus.REJECTED.value,
            verification_session_id=payload.verification_session_id,
            failure_reason=decision.reason,
            created_at=now,
        )
        db.add(payment)
        record_audit_event(
            db,
            session_id=session.id if session is not None else None,
            event_type=decision.audit_event_type,
            actor_user_id=actor_user_id,
            resource_type="payment",
            resource_id=payment_id,
            details={"reason": decision.reason},
        )
        db.commit()
        raise BackendError(decision.reason, f"Payment authorization rejected: {decision.reason}.", decision.http_status)

    # Atomic single-transaction consumption + debit:
    # 1. Atomically claim verification session (one-time use)
    if step_up is not None:
        consume_stmt = (
            update(PaymentVerification)
            .where(
                and_(
                    PaymentVerification.id == step_up.id,
                    PaymentVerification.owner_user_id == actor_user_id,
                    PaymentVerification.status == "APPROVED",
                    PaymentVerification.consumed_at.is_(None),
                )
            )
            .values(consumed_at=now, consumed_by_payment_id=payment_id)
        )
    else:
        assert session is not None
        consume_stmt = (
            update(KYCSession)
            .where(
                and_(
                    KYCSession.id == session.id,
                    KYCSession.owner_user_id == actor_user_id,
                    KYCSession.payment_consumed_at.is_(None),
                )
            )
            .values(
                payment_consumed_at=now,
                payment_consumed_by_payment_id=payment_id,
                updated_at=now,
            )
        )
    consume_res = db.execute(consume_stmt)
    if consume_res.rowcount != 1:
        db.rollback()
        record_audit_event(
            db,
            session_id=session.id if session is not None else None,
            event_type="PAYMENT_VERIFICATION_REPLAY_BLOCKED",
            actor_user_id=actor_user_id,
            resource_type="payment",
            resource_id=payment_id,
            details={"reason": "VERIFICATION_SESSION_ALREADY_CONSUMED"},
        )
        db.commit()
        raise BackendError(
            "VERIFICATION_SESSION_ALREADY_CONSUMED",
            "Payment authorization rejected: VERIFICATION_SESSION_ALREADY_CONSUMED.",
            409,
        )

    # 2. Lock wallet row (PostgreSQL) + conditional balance >= amount update (SQLite & PG)
    locked_wallet = db.scalar(
        select(Wallet).where(Wallet.id == wallet.id).with_for_update()
    )
    if locked_wallet is None or locked_wallet.status != "ACTIVE":
        db.rollback()
        raise BackendError("WALLET_INACTIVE", "Wallet is not active.", 409)

    debit_stmt = (
        update(Wallet)
        .where(
            and_(
                Wallet.id == wallet.id,
                Wallet.owner_user_id == actor_user_id,
                Wallet.status == "ACTIVE",
                Wallet.balance >= amount,
            )
        )
        .values(balance=Wallet.balance - amount, updated_at=now)
    )
    res = db.execute(debit_stmt)
    if res.rowcount != 1:
        db.rollback()
        record_audit_event(
            db,
            session_id=session.id if session is not None else None,
            event_type="PAYMENT_INSUFFICIENT_BALANCE",
            actor_user_id=actor_user_id,
            resource_type="payment",
            resource_id=payment_id,
            details={"amount": f"{amount:.2f}"},
        )
        db.commit()
        raise BackendError("INSUFFICIENT_BALANCE", "Insufficient wallet balance.", 409)

    payment = Payment(
        id=payment_id,
        payer_user_id=actor_user_id,
        wallet_id=wallet.id,
        amount=amount,
        currency=payload.currency,
        recipient_reference=payload.recipient_reference,
        status=PaymentStatus.AUTHORIZED.value,
        verification_session_id=payload.verification_session_id,
        created_at=now,
        authorized_at=now,
    )
    db.add(payment)
    record_audit_event(
        db,
        session_id=session.id if session is not None else None,
        event_type="PAYMENT_AUTHORIZATION_SUCCEEDED",
        actor_user_id=actor_user_id,
        resource_type="payment",
        resource_id=payment_id,
        details={"amount": f"{amount:.2f}", "currency": payload.currency},
    )
    db.commit()

    return PaymentAuthorizeResponse(
        payment_id=payment.id,
        status="AUTHORIZED",
        reason="PAYMENT_AUTHORIZED",
        amount=f"{amount:.2f}",
        currency=payment.currency,
        recipient_reference=payment.recipient_reference,
        authorized_at=now,
    )


def list_payments(db: Session, actor_user_id: str, limit: int = 50) -> PaymentHistoryResponse:
    """Return the caller's own payments, newest first."""
    rows = db.scalars(
        select(Payment)
        .where(Payment.payer_user_id == actor_user_id)
        .order_by(Payment.created_at.desc())
        .limit(limit)
    ).all()
    return PaymentHistoryResponse(
        items=[
            PaymentHistoryItem(
                payment_id=p.id,
                amount=f"{p.amount:.2f}",
                currency=p.currency,
                recipient_reference=p.recipient_reference,
                status=p.status,
                failure_reason=p.failure_reason,
                created_at=p.created_at if p.created_at.tzinfo else p.created_at.replace(tzinfo=timezone.utc),
                authorized_at=(
                    None
                    if p.authorized_at is None
                    else (p.authorized_at if p.authorized_at.tzinfo else p.authorized_at.replace(tzinfo=timezone.utc))
                ),
            )
            for p in rows
        ]
    )
