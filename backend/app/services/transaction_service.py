"""Transaction security pipeline (DEC-025): QR payments and user-to-user transfers.

Pipeline, all enforced on the server:

1. **Authenticated session** — a full account access token for an ACTIVE customer.
2. **Input validation** — amount, currency, note; QR payload size.
3. **Counterparty resolution** — a bank-signed QR (HMAC, expiry) or a phone number from the bank's own
   customer directory. Names come from the database, never from the client or the QR. Self-transfers,
   inactive recipients and failed-lookup bursts are refused.
4. **Risk policy** — per-transaction maximum, rolling 24 h outgoing limit, velocity limit, balance check.
   Flags: HIGH_VALUE (adds an OTP), NEW_RECIPIENT (informational).
5. **Strong authentication** — a face step-up (server-random head-turn challenge + match against the
   enrolled template) bound to this intent's id and amount, plus an OTP for high-value operations.
6. **Atomic execution** — claim the intent, consume the step-up once, debit the payer only if funds
   suffice, credit the payee, write double-entry ledger lines, all in one database transaction.
7. **Audit and receipt** — every decision is audited; the receipt shows what protected the operation
   (factors and check statuses, never raw scores).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.core.errors import BackendError
from app.models.audit_event import AuditEvent
from app.models.payment_verification import PaymentVerification
from app.models.transaction import (
    CounterpartyKind,
    IntentStatus,
    LedgerEntry,
    Merchant,
    Transaction,
    TransactionIntent,
    TransactionType,
)
from app.models.user import User
from app.models.wallet import Wallet
from app.schemas.biometric import PaymentVerificationChallengeResponse
from app.schemas.transaction import (
    CheckSummary,
    ConfirmIntentRequest,
    Counterparty,
    CreateIntentRequest,
    IntentResponse,
    OtpIssueResponse,
    ReceiptResponse,
    ReceiveQrResponse,
    SecuritySummary,
    WalletTransactionItem,
    WalletTransactionsResponse,
)
from app.schemas.wallet import PaymentVerificationCreateRequest
from app.security.qr_codes import sign_qr, verify_qr
from app.services import step_up_service
from app.services.audit_service import record_audit_event
from app.services.payment_policy import evaluate_step_up
from app.services.wallet_service import get_or_create_wallet

FACE = "FACE_VERIFICATION"
OTP = "OTP"
_PHONE_NATIONAL = re.compile(r"^[567]\d{8}$")
_CENT = Decimal("0.01")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _money(v: Decimal) -> str:
    return f"{Decimal(v).quantize(_CENT):.2f}"


def _err(code: str, message: str, status: int) -> BackendError:
    return BackendError(code, message, status)


# ------------------------------------------------------------------------------------- people & phones


def normalize_phone(raw: str) -> str:
    """Algerian mobile number to E.164 (+213XXXXXXXXX). Accepts 0661…, 661…, +213661…, 00213661…"""
    digits = re.sub(r"[\s.\-()]", "", raw or "")
    if digits.startswith("+213"):
        digits = digits[4:]
    elif digits.startswith("00213"):
        digits = digits[5:]
    elif digits.startswith("0"):
        digits = digits[1:]
    if not _PHONE_NATIONAL.match(digits):
        raise _err("INVALID_PHONE_NUMBER", "Enter an Algerian mobile number (05, 06 or 07).", 422)
    return f"+213{digits}"


def mask_phone(e164: Optional[str]) -> Optional[str]:
    if not e164 or len(e164) != 13:
        return None
    national = e164[4:]
    return f"+213 {national[0]}•• •• {national[5:7]} {national[7:9]}"


def display_user(user: User) -> str:
    """'Amine B.' from the full name; never the full surname, never the raw phone."""
    if user.full_name:
        parts = user.full_name.split()
        if len(parts) >= 2:
            return f"{parts[0]} {parts[-1][0].upper()}."
        return parts[0]
    masked = mask_phone(user.phone_number)
    return f"Client BEA {masked[-5:]}" if masked else "Client BEA"


def _active_customer(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if user is None or user.status != "ACTIVE":
        raise _err("ACCOUNT_NOT_ACTIVE", "Your account cannot make payments.", 403)
    return user


def _payer(db: Session, user_id: str) -> User:
    """An active customer whose identity a human has approved (accounts opened from MANUAL_REVIEW wait)."""
    user = _active_customer(db, user_id)
    if getattr(user, "kyc_badge", "APPROVED") == "PENDING_REVIEW":
        raise _err("KYC_REVIEW_PENDING", "Payments open once your identity check is approved.", 403)
    return user


# ------------------------------------------------------------------------------------- risk policy


def _outgoing_since(db: Session, user_id: str, since: datetime) -> tuple[Decimal, int]:
    total, count = db.execute(
        select(func.coalesce(func.sum(Transaction.amount), 0), func.count(Transaction.id)).where(
            Transaction.payer_user_id == user_id, Transaction.created_at >= since
        )
    ).one()
    return Decimal(str(total)).quantize(_CENT), int(count)


def _enforce_limits(db: Session, user_id: str, amount: Decimal, cfg: Settings) -> None:
    if amount > Decimal(cfg.transaction_max_amount):
        raise _err("AMOUNT_ABOVE_LIMIT", f"The maximum per operation is {cfg.transaction_max_amount} {cfg.supported_currency}.", 422)
    now = _utcnow()
    day_total, _ = _outgoing_since(db, user_id, now - timedelta(hours=24))
    if day_total + amount > Decimal(cfg.daily_outgoing_limit):
        raise _err("DAILY_LIMIT_EXCEEDED", "This operation would exceed your 24-hour limit.", 422)
    _, recent = _outgoing_since(db, user_id, now - timedelta(minutes=10))
    if recent >= cfg.max_outgoing_per_10_minutes:
        raise _err("VELOCITY_LIMIT_EXCEEDED", "Too many operations in a short time. Try again in a few minutes.", 429)


def _wallet_for(db: Session, owner_id: str) -> Optional[Wallet]:
    return db.scalar(select(Wallet).where(Wallet.owner_user_id == owner_id))


def _risk_flags(db: Session, payer_id: str, counterparty_id: str, amount: Decimal, cfg: Settings) -> list[str]:
    flags: list[str] = []
    if amount >= Decimal(cfg.high_value_otp_threshold):
        flags.append("HIGH_VALUE")
    seen = db.scalar(
        select(func.count(Transaction.id)).where(Transaction.payer_user_id == payer_id, Transaction.payee_id == counterparty_id)
    )
    if not seen:
        flags.append("NEW_RECIPIENT")
    return flags


# ------------------------------------------------------------------------------------- resolution


def _lookup_failures_last_hour(db: Session, user_id: str) -> int:
    return int(
        db.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.actor_user_id == user_id,
                AuditEvent.event_type == "RECIPIENT_LOOKUP_FAILED",
                AuditEvent.created_at >= _utcnow() - timedelta(hours=1),
            )
        )
        or 0
    )


def _resolve(db: Session, payer: User, payload: CreateIntentRequest, cfg: Settings) -> tuple[str, str, str, Optional[str], Optional[Decimal]]:
    """Return (kind, id, display, reference, fixed_amount)."""
    if payload.qr_payload is not None:
        claims = verify_qr(payload.qr_payload, cfg)
        if claims.currency != cfg.supported_currency:
            raise _err("UNSUPPORTED_CURRENCY", f"Currency '{claims.currency}' is not supported.", 422)
        if claims.kind == "M":
            if payload.type != "QR_PAYMENT":
                raise _err("QR_TYPE_MISMATCH", "This is a merchant code: use QR payment.", 422)
            merchant = db.get(Merchant, claims.subject_id)
            if merchant is None or merchant.status != "ACTIVE":
                raise _err("MERCHANT_UNAVAILABLE", "This merchant cannot receive payments.", 409)
            return CounterpartyKind.MERCHANT.value, merchant.id, merchant.display_name, merchant.city, claims.amount
        if payload.type != "TRANSFER":
            raise _err("QR_TYPE_MISMATCH", "This is a personal code: use a transfer.", 422)
        recipient = db.get(User, claims.subject_id)
        fixed = claims.amount  # a personal "request money" code may sign an amount
    else:
        fixed = None
        if _lookup_failures_last_hour(db, payer.id) >= cfg.recipient_lookup_max_failures_per_hour:
            raise _err("TOO_MANY_RECIPIENT_LOOKUPS", "Too many unknown numbers. Try again later.", 429)
        phone = normalize_phone(payload.recipient_phone or "")
        recipient = db.scalar(select(User).where(User.phone_number == phone))
        if recipient is None:
            record_audit_event(db, None, "RECIPIENT_LOOKUP_FAILED", actor_user_id=payer.id, resource_type="transaction_intent")
            db.commit()
            raise _err("RECIPIENT_NOT_FOUND", "No BEA customer uses this number.", 404)
    if recipient is None or recipient.status != "ACTIVE":
        raise _err("RECIPIENT_UNAVAILABLE", "This recipient cannot receive transfers.", 409)
    if recipient.id == payer.id:
        raise _err("SELF_TRANSFER_NOT_ALLOWED", "You cannot send money to yourself.", 422)
    return CounterpartyKind.USER.value, recipient.id, display_user(recipient), mask_phone(recipient.phone_number), fixed


# ------------------------------------------------------------------------------------- intents


def _intent_response(intent: TransactionIntent) -> IntentResponse:
    completed = []
    if intent.otp_verified_at is not None:
        completed.append(OTP)
    if intent.status == IntentStatus.COMPLETED.value:
        completed = list(intent.required_factors)
    return IntentResponse(
        intent_id=intent.id,
        type=intent.type,  # type: ignore[arg-type]
        status=intent.status,  # type: ignore[arg-type]
        amount=_money(intent.amount),
        currency=intent.currency,
        counterparty=Counterparty(
            kind=intent.counterparty_kind,  # type: ignore[arg-type]
            display_name=intent.counterparty_display,
            reference=intent.counterparty_reference,
            verified_by_bank=True,
        ),
        note=intent.note,
        required_factors=list(intent.required_factors),  # type: ignore[arg-type]
        completed_factors=completed,  # type: ignore[arg-type]
        risk_flags=list(intent.risk_flags),
        expires_at=_utc(intent.expires_at),  # type: ignore[arg-type]
        failure_reason=intent.failure_reason,
        transaction_id=intent.transaction_id,
    )


def create_intent(db: Session, actor_user_id: str, payload: CreateIntentRequest, cfg: Settings = default_settings) -> IntentResponse:
    payer = _payer(db, actor_user_id)
    if step_up_service.get_active_template(db, payer.id) is None:
        raise _err("BIOMETRIC_NOT_ENROLLED", "Complete account opening (face enrollment) before paying.", 409)
    kind, cp_id, display, reference, fixed = _resolve(db, payer, payload, cfg)
    if fixed is not None and payload.amount is not None and payload.amount != fixed:
        raise _err("AMOUNT_MISMATCH", "The amount does not match the amount in the QR code.", 422)
    amount = fixed if fixed is not None else payload.amount
    if amount is None:
        raise _err("AMOUNT_REQUIRED", "Enter an amount.", 422)
    amount = amount.quantize(_CENT)

    wallet = get_or_create_wallet(db, payer.id, cfg=cfg)
    if wallet.status != "ACTIVE":
        raise _err("WALLET_INACTIVE", "Your wallet is not active.", 409)
    _enforce_limits(db, payer.id, amount, cfg)
    if Decimal(wallet.balance) < amount:
        raise _err("INSUFFICIENT_BALANCE", "Insufficient balance.", 409)

    flags = _risk_flags(db, payer.id, cp_id, amount, cfg)
    if fixed is not None:
        flags.append("FIXED_AMOUNT_QR")
    factors = [FACE] + ([OTP] if "HIGH_VALUE" in flags else [])
    now = _utcnow()
    intent = TransactionIntent(
        id=f"txi_{uuid.uuid4().hex}",
        owner_user_id=payer.id,
        type=payload.type,
        amount=amount,
        currency=cfg.supported_currency,
        counterparty_kind=kind,
        counterparty_id=cp_id,
        counterparty_display=display,
        counterparty_reference=reference,
        note=(payload.note or "").strip() or None,
        required_factors=factors,
        risk_flags=flags,
        status=IntentStatus.PENDING.value,
        otp_attempts=0,
        created_at=now,
        expires_at=now + timedelta(seconds=cfg.transaction_intent_ttl_seconds),
    )
    db.add(intent)
    record_audit_event(
        db, None, "TRANSACTION_INTENT_CREATED", actor_user_id=payer.id, resource_type="transaction_intent",
        resource_id=intent.id,
        details={"type": payload.type, "amount": _money(amount), "counterparty_kind": kind, "risk_flags": flags,
                 "required_factors": factors},
    )
    db.commit()
    return _intent_response(intent)


def _owned_intent(db: Session, intent_id: str, actor_user_id: str) -> TransactionIntent:
    intent = db.get(TransactionIntent, intent_id)
    if intent is None or intent.owner_user_id != actor_user_id:
        raise _err("INTENT_NOT_FOUND", "Operation not found.", 404)
    return intent


def _reject(db: Session, intent: TransactionIntent, reason: str) -> None:
    db.execute(
        update(TransactionIntent)
        .where(TransactionIntent.id == intent.id, TransactionIntent.status == IntentStatus.PENDING.value)
        .values(status=IntentStatus.REJECTED.value, failure_reason=reason)
        .execution_options(synchronize_session=False)
    )
    record_audit_event(db, None, "TRANSACTION_REJECTED", actor_user_id=intent.owner_user_id,
                       resource_type="transaction_intent", resource_id=intent.id, details={"reason": reason})
    db.commit()
    db.refresh(intent)


def _require_pending(db: Session, intent: TransactionIntent) -> None:
    if intent.status != IntentStatus.PENDING.value:
        raise _err("INTENT_NOT_PENDING", f"This operation is already {intent.status.lower()}.", 409)
    if _utc(intent.expires_at) <= _utcnow():  # type: ignore[operator]
        _reject(db, intent, "INTENT_EXPIRED")
        raise _err("INTENT_EXPIRED", "This operation expired. Start again.", 409)


def get_intent(db: Session, intent_id: str, actor_user_id: str) -> IntentResponse:
    return _intent_response(_owned_intent(db, intent_id, actor_user_id))


def cancel_intent(db: Session, intent_id: str, actor_user_id: str) -> IntentResponse:
    intent = _owned_intent(db, intent_id, actor_user_id)
    _require_pending(db, intent)
    intent.status = IntentStatus.CANCELLED.value
    record_audit_event(db, None, "TRANSACTION_CANCELLED", actor_user_id=actor_user_id,
                       resource_type="transaction_intent", resource_id=intent.id)
    db.commit()
    return _intent_response(intent)


def start_face_verification(
    db: Session, intent_id: str, actor_user_id: str, cfg: Settings = default_settings
) -> PaymentVerificationChallengeResponse:
    """Issue the head-turn challenge bound to this intent (its id is the step-up's recipient reference)."""
    intent = _owned_intent(db, intent_id, actor_user_id)
    _require_pending(db, intent)
    challenge = step_up_service.create_verification(
        db, actor_user_id,
        PaymentVerificationCreateRequest(amount=intent.amount, currency=intent.currency, recipient_reference=intent.id),
        cfg=cfg,
    )
    intent.verification_id = challenge.verification_id
    db.commit()
    return challenge


# ------------------------------------------------------------------------------------- OTP


def _otp_mac(intent_id: str, code: str, cfg: Settings) -> str:
    key = hmac.new(cfg.resolve_qr_signing_key(), b"transaction-otp", hashlib.sha256).digest()
    return hmac.new(key, f"{intent_id}:{code}".encode("ascii"), hashlib.sha256).hexdigest()


def issue_otp(db: Session, intent_id: str, actor_user_id: str, cfg: Settings = default_settings) -> OtpIssueResponse:
    intent = _owned_intent(db, intent_id, actor_user_id)
    _require_pending(db, intent)
    if OTP not in intent.required_factors:
        raise _err("OTP_NOT_REQUIRED", "This operation does not need a code.", 409)
    if not cfg.dev_channels_enabled:
        # No SMS gateway is integrated: fail closed rather than pretend a code was sent.
        raise _err("OTP_DELIVERY_UNAVAILABLE", "Codes cannot be sent right now.", 503)
    if intent.otp_attempts >= cfg.otp_max_attempts:
        raise _err("OTP_ATTEMPTS_EXCEEDED", "Too many wrong codes.", 409)
    code = f"{secrets.randbelow(10**6):06d}"
    now = _utcnow()
    intent.otp_hash = _otp_mac(intent.id, code, cfg)
    intent.otp_expires_at = now + timedelta(seconds=cfg.otp_ttl_seconds)
    record_audit_event(db, None, "TRANSACTION_OTP_ISSUED", actor_user_id=actor_user_id,
                       resource_type="transaction_intent", resource_id=intent.id, details={"delivery": "SIMULATED_DEV_CHANNEL"})
    db.commit()
    return OtpIssueResponse(
        intent_id=intent.id, expires_at=intent.otp_expires_at, attempts_remaining=cfg.otp_max_attempts - intent.otp_attempts,
        delivery="SIMULATED_DEV_CHANNEL", dev_code=code,
    )


def _check_otp(db: Session, intent: TransactionIntent, code: Optional[str], cfg: Settings) -> None:
    if intent.otp_verified_at is not None:
        return
    if intent.otp_hash is None or intent.otp_expires_at is None:
        raise _err("OTP_REQUIRED", "Request and enter the code sent to you.", 409)
    if _utc(intent.otp_expires_at) <= _utcnow():  # type: ignore[operator]
        raise _err("OTP_EXPIRED", "The code expired. Request a new one.", 409)
    if code is None:
        raise _err("OTP_REQUIRED", "Enter the code sent to you.", 409)
    if not hmac.compare_digest(_otp_mac(intent.id, code, cfg), intent.otp_hash):
        db.execute(
            update(TransactionIntent).where(TransactionIntent.id == intent.id)
            .values(otp_attempts=TransactionIntent.otp_attempts + 1).execution_options(synchronize_session=False)
        )
        record_audit_event(db, None, "TRANSACTION_OTP_FAILED", actor_user_id=intent.owner_user_id,
                           resource_type="transaction_intent", resource_id=intent.id)
        db.commit()
        db.refresh(intent)
        if intent.otp_attempts >= cfg.otp_max_attempts:
            _reject(db, intent, "OTP_ATTEMPTS_EXCEEDED")
            raise _err("OTP_ATTEMPTS_EXCEEDED", "Too many wrong codes. The operation was cancelled.", 409)
        raise _err("OTP_INVALID", "Wrong code.", 422)
    intent.otp_verified_at = _utcnow()
    db.commit()


# ------------------------------------------------------------------------------------- execution


def _security_summary(intent: TransactionIntent, verification: PaymentVerification) -> dict:
    result = verification.result or {}

    def part(name: str) -> dict:
        p = result.get(name) or {}
        return {"status": str(p.get("status", "UNKNOWN")), "method": p.get("method")}

    return {
        "factors": ["SESSION", *intent.required_factors],
        "verification_id": verification.id,
        "verified_at": _utc(verification.executed_at).isoformat() if verification.executed_at else None,  # type: ignore[union-attr]
        "liveness": part("temporal_liveness"),
        "face_match": part("identity_match"),
        "anti_spoofing": part("passive_anti_spoofing"),
        "otp_verified": intent.otp_verified_at is not None,
    }


def confirm_intent(
    db: Session, intent_id: str, actor_user_id: str, payload: ConfirmIntentRequest, cfg: Settings = default_settings
) -> ReceiptResponse:
    intent = _owned_intent(db, intent_id, actor_user_id)
    _require_pending(db, intent)
    payer = _payer(db, actor_user_id)
    if OTP in intent.required_factors:
        _check_otp(db, intent, payload.otp, cfg)

    verification = db.get(PaymentVerification, payload.verification_id)
    decision = evaluate_step_up(
        actor_user_id=actor_user_id, verification=verification, amount=intent.amount, currency=intent.currency,
        recipient_reference=intent.id, cfg=cfg,
    )
    if not decision.authorized:
        record_audit_event(db, None, decision.audit_event_type, actor_user_id=actor_user_id,
                           resource_type="transaction_intent", resource_id=intent.id, details={"reason": decision.reason})
        db.commit()
        raise _err(decision.reason, "Face verification does not authorise this operation.", decision.http_status)
    assert verification is not None

    payer_wallet = get_or_create_wallet(db, payer.id, cfg=cfg)
    if intent.counterparty_kind == CounterpartyKind.USER.value:
        recipient = db.get(User, intent.counterparty_id)
        if recipient is None or recipient.status != "ACTIVE":
            _reject(db, intent, "RECIPIENT_UNAVAILABLE")
            raise _err("RECIPIENT_UNAVAILABLE", "This recipient cannot receive transfers.", 409)
        payee_wallet = get_or_create_wallet(db, recipient.id, cfg=cfg)
    else:
        merchant = db.get(Merchant, intent.counterparty_id)
        payee_wallet = _wallet_for(db, intent.counterparty_id)
        if merchant is None or merchant.status != "ACTIVE" or payee_wallet is None:
            _reject(db, intent, "MERCHANT_UNAVAILABLE")
            raise _err("MERCHANT_UNAVAILABLE", "This merchant cannot receive payments.", 409)
    try:
        _enforce_limits(db, payer.id, intent.amount, cfg)  # re-checked at execution time
    except BackendError as exc:
        _reject(db, intent, exc.code)
        raise

    now = _utcnow()
    txn_id = f"txn_{uuid.uuid4().hex[:20]}"
    amount = Decimal(intent.amount).quantize(_CENT)

    # ---- one database transaction from here: any failure rolls everything back ----
    claimed = db.execute(
        update(TransactionIntent)
        .where(TransactionIntent.id == intent.id, TransactionIntent.owner_user_id == actor_user_id,
               TransactionIntent.status == IntentStatus.PENDING.value)
        .values(status=IntentStatus.COMPLETED.value, completed_at=now, transaction_id=txn_id, verification_id=verification.id)
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        db.rollback()
        raise _err("INTENT_NOT_PENDING", "This operation was already processed.", 409)
    consumed = db.execute(
        update(PaymentVerification)
        .where(and_(PaymentVerification.id == verification.id, PaymentVerification.owner_user_id == actor_user_id,
                    PaymentVerification.status == "APPROVED", PaymentVerification.consumed_at.is_(None)))
        .values(consumed_at=now, consumed_by_payment_id=txn_id)
        .execution_options(synchronize_session=False)
    ).rowcount
    if consumed != 1:
        db.rollback()
        raise _err("VERIFICATION_SESSION_ALREADY_CONSUMED", "This face verification was already used.", 409)
    debited = db.execute(
        update(Wallet)
        .where(and_(Wallet.id == payer_wallet.id, Wallet.status == "ACTIVE", Wallet.balance >= amount))
        .values(balance=Wallet.balance - amount, updated_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount
    if debited != 1:
        db.rollback()
        _reject(db, intent, "INSUFFICIENT_BALANCE")
        raise _err("INSUFFICIENT_BALANCE", "Insufficient balance.", 409)
    credited = db.execute(
        update(Wallet)
        .where(and_(Wallet.id == payee_wallet.id, Wallet.status == "ACTIVE"))
        .values(balance=Wallet.balance + amount, updated_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount
    if credited != 1:
        db.rollback()
        _reject(db, intent, "PAYEE_UNAVAILABLE")
        raise _err("PAYEE_UNAVAILABLE", "The recipient account cannot be credited.", 409)

    payer_balance = Decimal(str(db.scalar(select(Wallet.balance).where(Wallet.id == payer_wallet.id))))
    payee_balance = Decimal(str(db.scalar(select(Wallet.balance).where(Wallet.id == payee_wallet.id))))
    db.refresh(intent)
    db.refresh(verification)
    security = _security_summary(intent, verification)
    txn = Transaction(
        id=txn_id, intent_id=intent.id, type=intent.type, payer_user_id=payer.id, payee_kind=intent.counterparty_kind,
        payee_id=intent.counterparty_id, payee_display=intent.counterparty_display, payer_display=display_user(payer),
        amount=amount, currency=intent.currency, note=intent.note, status="COMPLETED", verification_id=verification.id,
        security=security, created_at=now,
    )
    db.add(txn)
    db.flush()
    db.add_all([
        LedgerEntry(id=f"led_{uuid.uuid4().hex[:20]}", transaction_id=txn_id, wallet_id=payer_wallet.id, direction="DEBIT",
                    amount=amount, balance_after=payer_balance, created_at=now),
        LedgerEntry(id=f"led_{uuid.uuid4().hex[:20]}", transaction_id=txn_id, wallet_id=payee_wallet.id, direction="CREDIT",
                    amount=amount, balance_after=payee_balance, created_at=now),
    ])
    record_audit_event(
        db, None, "TRANSACTION_COMPLETED", actor_user_id=payer.id, resource_type="transaction", resource_id=txn_id,
        details={"intent_id": intent.id, "type": intent.type, "amount": _money(amount), "counterparty_kind": intent.counterparty_kind,
                 "factors": security["factors"], "verification_id": verification.id},
    )
    db.commit()
    return _receipt(txn, viewer_is_payer=True, balance_after=payer_balance)


# ------------------------------------------------------------------------------------- receipts & history


def reference_code(txn_id: str) -> str:
    return f"BEA-{txn_id[4:12].upper()}"


def _receipt(txn: Transaction, *, viewer_is_payer: bool, balance_after: Optional[Decimal]) -> ReceiptResponse:
    sec = txn.security or {}
    security = None
    if viewer_is_payer:
        security = SecuritySummary(
            factors=list(sec.get("factors", [])),
            verification_id=str(sec.get("verification_id", txn.verification_id)),
            verified_at=sec.get("verified_at"),
            liveness=CheckSummary(**(sec.get("liveness") or {"status": "UNKNOWN"})),
            face_match=CheckSummary(**(sec.get("face_match") or {"status": "UNKNOWN"})),
            anti_spoofing=CheckSummary(**(sec.get("anti_spoofing") or {"status": "UNKNOWN"})),
            otp_verified=bool(sec.get("otp_verified")),
        )
    return ReceiptResponse(
        transaction_id=txn.id,
        reference=reference_code(txn.id),
        type=txn.type,  # type: ignore[arg-type]
        status=txn.status,
        direction="DEBIT" if viewer_is_payer else "CREDIT",
        amount=_money(txn.amount),
        currency=txn.currency,
        payer_display=txn.payer_display,
        payee_display=txn.payee_display,
        note=txn.note,
        created_at=_utc(txn.created_at),  # type: ignore[arg-type]
        balance_after=None if balance_after is None else _money(balance_after),
        security=security,
    )


def get_receipt(db: Session, txn_id: str, actor_user_id: str) -> ReceiptResponse:
    txn = db.get(Transaction, txn_id)
    if txn is None or actor_user_id not in (txn.payer_user_id, txn.payee_id):
        raise _err("TRANSACTION_NOT_FOUND", "Transaction not found.", 404)  # same answer for "not yours"
    is_payer = txn.payer_user_id == actor_user_id
    wallet = _wallet_for(db, actor_user_id)
    entry = None
    if wallet is not None:
        entry = db.scalar(select(LedgerEntry).where(LedgerEntry.transaction_id == txn.id, LedgerEntry.wallet_id == wallet.id))
    return _receipt(txn, viewer_is_payer=is_payer, balance_after=None if entry is None else Decimal(entry.balance_after))


def list_wallet_transactions(db: Session, actor_user_id: str, limit: int = 50) -> WalletTransactionsResponse:
    wallet = _wallet_for(db, actor_user_id)
    if wallet is None:
        return WalletTransactionsResponse(items=[])
    rows = db.execute(
        select(LedgerEntry, Transaction)
        .join(Transaction, Transaction.id == LedgerEntry.transaction_id)
        .where(LedgerEntry.wallet_id == wallet.id)
        .order_by(LedgerEntry.created_at.desc(), LedgerEntry.id.desc())
        .limit(limit)
    ).all()
    return WalletTransactionsResponse(items=[
        WalletTransactionItem(
            transaction_id=t.id, reference=reference_code(t.id), type=t.type,  # type: ignore[arg-type]
            direction=e.direction,  # type: ignore[arg-type]
            amount=_money(e.amount), currency=t.currency,
            counterparty_display=t.payee_display if e.direction == "DEBIT" else t.payer_display,
            note=t.note, created_at=_utc(e.created_at),  # type: ignore[arg-type]
            balance_after=_money(e.balance_after),
        )
        for e, t in rows
    ])


def receive_qr(db: Session, actor_user_id: str, amount: Optional[Decimal], cfg: Settings = default_settings) -> ReceiveQrResponse:
    user = _active_customer(db, actor_user_id)
    payload, expires = sign_qr("U", user.id, currency=cfg.supported_currency, amount=amount,
                               ttl_seconds=cfg.personal_qr_ttl_minutes * 60, cfg=cfg)
    return ReceiveQrResponse(
        qr_payload=payload,
        expires_at=None if expires is None else datetime.fromtimestamp(expires, tz=timezone.utc),
        display_name=display_user(user),
        phone_masked=mask_phone(user.phone_number),
        amount=None if amount is None else _money(amount),
        currency=cfg.supported_currency,
    )


# ------------------------------------------------------------------------------------- merchants


def create_merchant(db: Session, display_name: str, city: Optional[str] = None, cfg: Settings = default_settings) -> Merchant:
    name = display_name.strip()
    if not (2 <= len(name) <= 100):
        raise _err("MERCHANT_INVALID", "Merchant name must be 2-100 characters.", 422)
    merchant = Merchant(id=f"mrc_{uuid.uuid4().hex[:16]}", display_name=name, city=(city or "").strip() or None,
                        status="ACTIVE", created_at=_utcnow())
    db.add(merchant)
    # Merchant settlement wallet starts empty (customer wallets get the simulated opening balance).
    db.add(Wallet(id=f"wal_{uuid.uuid4().hex[:12]}", owner_user_id=merchant.id, currency=cfg.supported_currency,
                  balance=Decimal("0.00"), status="ACTIVE"))
    record_audit_event(db, None, "MERCHANT_CREATED", resource_type="merchant", resource_id=merchant.id)
    db.commit()
    return merchant


def merchant_qr(merchant: Merchant, amount: Optional[Decimal], cfg: Settings = default_settings, ttl_seconds: Optional[int] = None) -> str:
    payload, _ = sign_qr("M", merchant.id, currency=cfg.supported_currency, amount=amount, ttl_seconds=ttl_seconds, cfg=cfg)
    return payload
