"""Bank-signed QR payloads for merchant payments and personal "receive" codes (DEC-025).

Format: ``BEAQR1.<base64url(canonical JSON)>.<base64url(HMAC-SHA256)>``. The JSON carries only what the
server needs to resolve the counterparty; the server re-reads everything from its database after the
signature check, so a QR can never set a name, balance or approval. Tampered, unknown-version, oversized
or expired payloads are rejected with a stable reason code.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal, Optional

from app.core.config import Settings, settings as default_settings
from app.core.errors import BackendError

PREFIX = "BEAQR1"
MAX_PAYLOAD_LENGTH = 512
QrKind = Literal["M", "U"]  # merchant, user (personal receive code)


@dataclass(frozen=True)
class QrClaims:
    kind: QrKind
    subject_id: str  # merchant id or user id
    amount: Optional[Decimal]  # fixed amount, or None when the payer enters it
    currency: str
    nonce: str
    expires_at: Optional[int]  # unix seconds, or None for a static merchant code


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(body: str, cfg: Settings) -> bytes:
    return hmac.new(cfg.resolve_qr_signing_key(), f"{PREFIX}.{body}".encode("ascii"), hashlib.sha256).digest()


def sign_qr(
    kind: QrKind,
    subject_id: str,
    *,
    currency: str,
    amount: Optional[Decimal] = None,
    ttl_seconds: Optional[int] = None,
    cfg: Settings = default_settings,
) -> tuple[str, Optional[int]]:
    """Return (payload, expires_at). Amount is quantised to 2 decimals."""
    expires_at = int(time.time()) + ttl_seconds if ttl_seconds else None
    claims = {
        "v": 1,
        "t": kind,
        "id": subject_id,
        "a": None if amount is None else f"{amount.quantize(Decimal('0.01')):.2f}",
        "c": currency,
        "n": secrets.token_hex(8),
        "e": expires_at,
    }
    body = _b64(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    return f"{PREFIX}.{body}.{_b64(_mac(body, cfg))}", expires_at


def _invalid(reason: str) -> BackendError:
    return BackendError(reason, "This QR code is not a valid BEA code.", 422)


def verify_qr(payload: str, cfg: Settings = default_settings, now: Optional[float] = None) -> QrClaims:
    """Check structure, signature (constant time) and expiry; raise QR_INVALID / QR_EXPIRED."""
    if not isinstance(payload, str) or len(payload) > MAX_PAYLOAD_LENGTH:
        raise _invalid("QR_INVALID")
    parts = payload.strip().split(".")
    if len(parts) != 3 or parts[0] != PREFIX:
        raise _invalid("QR_INVALID")
    _, body, sig = parts
    try:
        signature = _unb64(sig)
        claims = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError):
        raise _invalid("QR_INVALID") from None
    if not hmac.compare_digest(signature, _mac(body, cfg)):
        raise _invalid("QR_SIGNATURE_INVALID")
    if not isinstance(claims, dict) or claims.get("v") != 1 or claims.get("t") not in ("M", "U"):
        raise _invalid("QR_INVALID")
    subject, currency = claims.get("id"), claims.get("c")
    if not isinstance(subject, str) or not subject or not isinstance(currency, str):
        raise _invalid("QR_INVALID")
    expires_at = claims.get("e")
    if expires_at is not None:
        if not isinstance(expires_at, int):
            raise _invalid("QR_INVALID")
        if (now if now is not None else time.time()) >= expires_at:
            raise BackendError("QR_EXPIRED", "This QR code has expired. Ask for a new one.", 422)
    amount: Optional[Decimal] = None
    if claims.get("a") is not None:
        try:
            amount = Decimal(str(claims["a"]))
        except InvalidOperation:
            raise _invalid("QR_INVALID") from None
        if not amount.is_finite() or amount <= 0:
            raise _invalid("QR_INVALID")
    return QrClaims(claims["t"], subject, amount, currency, str(claims.get("n", "")), expires_at)
