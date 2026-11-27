"""Server-side payment biometric authorization policy."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional, Protocol

from app.core.config import Settings, settings as default_settings
from app.models.kyc_session import KYCSession, KYCState
from app.models.payment_verification import PaymentVerification


@dataclass(frozen=True)
class PolicyDecision:
    authorized: bool
    reason: str
    http_status: int
    audit_event_type: str


class PaymentAuthorizationPolicy(Protocol):
    """Abstract policy deciding whether a verification session authorizes payment."""

    def evaluate(
        self,
        actor_user_id: str,
        session: Optional[KYCSession],
        cfg: Settings,
    ) -> PolicyDecision:
        ...


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


class DefaultPaymentAuthorizationPolicy:
    """Authoritative biometric payment policy.

    Rejects payment authorization unless:
    1. Verification session exists and belongs to the authenticated payer.
    2. Session is not expired and verification evidence is fresh.
    3. Authoritative state is BIOMETRIC_APPROVED with overall APPROVED, and liveness per
       `Settings.liveness_policy`: "strict_pad" requires passive PAD PASS + temporal PASS;
       "active_challenge" (DEC-015, prototype) accepts temporal PASS from the ACTIVE_CHALLENGE
       method with PAD PASS or UNAVAILABLE (weak liveness, not anti-spoofing).
    """

    def evaluate(
        self,
        actor_user_id: str,
        session: Optional[KYCSession],
        cfg: Settings = default_settings,
    ) -> PolicyDecision:
        if session is None:
            return PolicyDecision(
                authorized=False,
                reason="VERIFICATION_SESSION_NOT_FOUND",
                http_status=404,
                audit_event_type="PAYMENT_INVALID_VERIFICATION",
            )

        if session.owner_user_id != actor_user_id:
            return PolicyDecision(
                authorized=False,
                reason="VERIFICATION_OWNERSHIP_VIOLATION",
                http_status=403,
                audit_event_type="PAYMENT_VERIFICATION_OWNERSHIP_VIOLATION",
            )

        if session.payment_consumed_at is not None:
            return PolicyDecision(
                authorized=False,
                reason="VERIFICATION_SESSION_ALREADY_CONSUMED",
                http_status=409,
                audit_event_type="PAYMENT_VERIFICATION_REPLAY_BLOCKED",
            )

        now = datetime.now(timezone.utc)
        if session.state == KYCState.EXPIRED.value or _ensure_utc(session.expires_at) <= now:
            return PolicyDecision(
                authorized=False,
                reason="VERIFICATION_SESSION_EXPIRED",
                http_status=409,
                audit_event_type="PAYMENT_EXPIRED_VERIFICATION",
            )

        vr = session.verification_result
        if not isinstance(vr, dict):
            return PolicyDecision(
                authorized=False,
                reason="BIOMETRIC_VERIFICATION_INSUFFICIENT",
                http_status=409,
                audit_event_type="PAYMENT_BIOMETRIC_BLOCKED",
            )

        executed_at_raw = vr.get("executed_at")
        if not isinstance(executed_at_raw, str):
            return PolicyDecision(
                authorized=False,
                reason="BIOMETRIC_VERIFICATION_INSUFFICIENT",
                http_status=409,
                audit_event_type="PAYMENT_INVALID_VERIFICATION",
            )

        try:
            executed_at = _ensure_utc(datetime.fromisoformat(executed_at_raw))
        except ValueError:
            return PolicyDecision(
                authorized=False,
                reason="BIOMETRIC_VERIFICATION_INSUFFICIENT",
                http_status=409,
                audit_event_type="PAYMENT_INVALID_VERIFICATION",
            )

        max_age = timedelta(minutes=cfg.payment_verification_max_age_minutes)
        if now - executed_at > max_age:
            return PolicyDecision(
                authorized=False,
                reason="VERIFICATION_EXPIRED_STALE",
                http_status=409,
                audit_event_type="PAYMENT_EXPIRED_VERIFICATION",
            )

        passive_status = (vr.get("passive_anti_spoofing") or {}).get("status")
        temporal = vr.get("temporal_liveness") or {}
        temporal_status = temporal.get("status")
        overall_status = vr.get("overall_status")

        if cfg.liveness_policy == "active_challenge":
            # DEC-015 (prototype only): accept a server-issued active challenge as WEAK liveness while
            # passive PAD is unavailable. A PAD FAIL still blocks; this never treats the challenge as PAD.
            liveness_ok = (
                temporal_status == "PASS"
                and temporal.get("method") == "ACTIVE_CHALLENGE"
                and passive_status in ("PASS", "UNAVAILABLE")
            )
        else:
            liveness_ok = passive_status == "PASS" and temporal_status == "PASS"

        if (
            session.state == KYCState.BIOMETRIC_APPROVED.value
            and overall_status == "APPROVED"
            and liveness_ok
        ):
            return PolicyDecision(
                authorized=True,
                reason="PAYMENT_AUTHORIZED",
                http_status=200,
                audit_event_type="PAYMENT_AUTHORIZATION_SUCCEEDED",
            )

        return PolicyDecision(
            authorized=False,
            reason="BIOMETRIC_VERIFICATION_INSUFFICIENT",
            http_status=409,
            audit_event_type="PAYMENT_BIOMETRIC_BLOCKED",
        )


def evaluate_step_up(
    actor_user_id: str,
    verification: Optional[PaymentVerification],
    amount: Decimal,
    currency: str,
    recipient_reference: str,
    cfg: Settings = default_settings,
) -> PolicyDecision:
    """Authorise a payment from a payment step-up verification (DEC-017).

    The verification must belong to the payer, be APPROVED and unused, be fresh, and match the
    exact payment intent it was issued for. Only meaningful under `liveness_policy="active_challenge"`:
    under `strict_pad` no step-up can reach APPROVED.
    """
    if verification is None:
        return PolicyDecision(False, "VERIFICATION_SESSION_NOT_FOUND", 404, "PAYMENT_INVALID_VERIFICATION")
    if verification.owner_user_id != actor_user_id:
        return PolicyDecision(
            False, "VERIFICATION_OWNERSHIP_VIOLATION", 403, "PAYMENT_VERIFICATION_OWNERSHIP_VIOLATION"
        )
    if verification.consumed_at is not None:
        return PolicyDecision(
            False, "VERIFICATION_SESSION_ALREADY_CONSUMED", 409, "PAYMENT_VERIFICATION_REPLAY_BLOCKED"
        )
    if verification.status != "APPROVED" or verification.executed_at is None:
        return PolicyDecision(False, "VERIFICATION_NOT_APPROVED", 409, "PAYMENT_BIOMETRIC_BLOCKED")
    if cfg.liveness_policy != "active_challenge":
        return PolicyDecision(False, "BIOMETRIC_VERIFICATION_INSUFFICIENT", 409, "PAYMENT_BIOMETRIC_BLOCKED")
    if datetime.now(timezone.utc) - _ensure_utc(verification.executed_at) > timedelta(
        minutes=cfg.payment_verification_max_age_minutes
    ):
        return PolicyDecision(False, "VERIFICATION_EXPIRED_STALE", 409, "PAYMENT_EXPIRED_VERIFICATION")
    if (
        verification.amount.quantize(Decimal("0.01")) != amount.quantize(Decimal("0.01"))
        or verification.currency != currency
        or verification.recipient_reference != recipient_reference
    ):
        return PolicyDecision(False, "VERIFICATION_PAYMENT_MISMATCH", 409, "PAYMENT_VERIFICATION_MISMATCH")
    return PolicyDecision(True, "PAYMENT_AUTHORIZED", 200, "PAYMENT_AUTHORIZATION_SUCCEEDED")
