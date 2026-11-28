"""Transaction security pipeline (DEC-025): QR payments, transfers, wallet consultation, receipts.

The face step-up AI is scripted (approved / rejected) through the verification-adapter dependency; the real
pipeline is covered elsewhere. Everything else runs for real: signed QR checks, risk policy, OTP, atomic
double-entry execution, replay protection and receipts.
"""

from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import func, select

from app.ai.verification_adapter import StepUpOutcome
from app.api.v1.kyc import get_verification_adapter
from app.core.config import Settings
from app.models.biometric_template import BiometricTemplate
from app.models.transaction import LedgerEntry, Merchant, Transaction, TransactionIntent
from app.models.user import User
from app.models.wallet import Wallet
from app.schemas.kyc import ComponentCheckResult
from app.security.jwt import create_access_token
from app.services import transaction_service
from tests.test_liveness_challenge import _static_video_bytes


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:  # overrides conftest
    return Settings(
        app_env="development",
        jwt_secret_key="test-only-ephemeral-signing-key-32bytes!",
        biometric_storage_dir=tmp_path / "private_media",
        liveness_policy="active_challenge",
        qr_signing_key="test-only-qr-signing-key-0123456789abcdef",
    )


class _ScriptedStepUp:
    def __init__(self) -> None:
        self.status = "APPROVED"

    def verify_step_up(self, verification_id, video_path, expected_sequence, template_embedding) -> StepUpOutcome:
        ok = self.status == "APPROVED"
        check = lambda s, m=None: ComponentCheckResult(status=s, measurable=True, score=0.9 if ok else 0.1, detail="scripted", method=m)  # noqa: E731
        return StepUpOutcome(
            status=self.status, reason="STEP_UP_APPROVED" if ok else "IDENTITY_MISMATCH",
            temporal_liveness=check("PASS", "ACTIVE_CHALLENGE"), identity_match=check("PASS" if ok else "FAIL"),
            executed_at=datetime.now(timezone.utc), latency_ms=1.0, passive_anti_spoofing=check("PASS"),
        )


@pytest.fixture()
def ai(client) -> _ScriptedStepUp:
    scripted = _ScriptedStepUp()
    client.app.dependency_overrides[get_verification_adapter] = lambda: scripted
    return scripted


def _customer(db_session_factory, cfg: Settings, name: str, phone: str, enrolled: bool = True) -> dict:
    with db_session_factory() as db:
        user = User(id=f"usr_{uuid.uuid4().hex[:12]}", customer_number=f"BEA-{uuid.uuid4().hex[:8].upper()}",
                    full_name=name, phone_number=phone, status="ACTIVE", failed_biometric_logins=0)
        db.add(user)
        if enrolled:
            emb = (np.ones(128) / np.sqrt(128)).astype(np.float32)
            db.add(BiometricTemplate(id=f"btpl_{uuid.uuid4().hex[:12]}", owner_user_id=user.id, embedding=emb.tobytes(),
                                     model="sface_2021dec", source_session_id="kyc_test", active=True))
        db.commit()
        uid = user.id
    token, _ = create_access_token(uid, cfg=cfg)
    return {"id": uid, "h": {"Authorization": f"Bearer {token}"}}


@pytest.fixture()
def alice(db_session_factory, test_settings):
    return _customer(db_session_factory, test_settings, "Alice Benali", "+213661234545")


@pytest.fixture()
def bob(db_session_factory, test_settings):
    return _customer(db_session_factory, test_settings, "Bob Kaci", "+213770112233")


@pytest.fixture()
def merchant(db_session_factory, test_settings) -> Merchant:
    with db_session_factory() as db:
        m = transaction_service.create_merchant(db, "Supermarché El Amir", "Alger", cfg=test_settings)
        db.expunge(m)
        return m


def _balance(db_session_factory, owner: str) -> Decimal:
    with db_session_factory() as db:
        return Decimal(str(db.scalar(select(Wallet.balance).where(Wallet.owner_user_id == owner))))


def _face(client, who, intent_id: str, tmp_path: Path) -> str:
    ch = client.post(f"/api/v1/transactions/intents/{intent_id}/face-verification", headers=who["h"])
    assert ch.status_code == 201, ch.text
    vid = ch.json()["verification_id"]
    up = client.put(f"/api/v1/payments/verifications/{vid}/video", content=_static_video_bytes(tmp_path),
                    headers={**who["h"], "Content-Type": "video/x-msvideo"})
    assert up.status_code == 200, up.text
    return vid


def _transfer(client, who, phone: str, amount: str, note: str | None = None):
    body = {"type": "TRANSFER", "recipient_phone": phone, "amount": amount}
    if note:
        body["note"] = note
    return client.post("/api/v1/transactions/intents", json=body, headers=who["h"])


# ------------------------------------------------------------------------------------------ transfers


def test_transfer_by_phone_moves_money_atomically_and_shows_a_receipt(client, ai, alice, bob, db_session_factory, test_settings, tmp_path) -> None:
    client.get("/api/v1/wallet", headers=bob["h"])  # bob's wallet exists before
    r = _transfer(client, alice, "0770 11 22 33", "1500", note="Loyer")
    assert r.status_code == 201, r.text
    intent = r.json()
    assert intent["counterparty"] == {"kind": "USER", "display_name": "Bob K.", "reference": "+213 7•• •• 22 33",
                                      "verified_by_bank": True}
    assert intent["required_factors"] == ["FACE_VERIFICATION"] and "NEW_RECIPIENT" in intent["risk_flags"]

    vid = _face(client, alice, intent["intent_id"], tmp_path)
    c = client.post(f"/api/v1/transactions/intents/{intent['intent_id']}/confirm", json={"verification_id": vid}, headers=alice["h"])
    assert c.status_code == 200, c.text
    receipt = c.json()
    assert receipt["direction"] == "DEBIT" and receipt["amount"] == "1500.00" and receipt["payee_display"] == "Bob K."
    assert receipt["balance_after"] == "8500.00" and receipt["reference"].startswith("BEA-")
    sec = receipt["security"]
    assert sec["factors"] == ["SESSION", "FACE_VERIFICATION"] and sec["verification_id"] == vid
    assert sec["liveness"] == {"status": "PASS", "method": "ACTIVE_CHALLENGE"} and sec["face_match"]["status"] == "PASS"
    assert "score" not in json.dumps(receipt)

    assert _balance(db_session_factory, alice["id"]) == Decimal("8500.00")
    assert _balance(db_session_factory, bob["id"]) == Decimal("11500.00")
    with db_session_factory() as db:
        entries = db.scalars(select(LedgerEntry).where(LedgerEntry.transaction_id == receipt["transaction_id"])).all()
        assert sorted(e.direction for e in entries) == ["CREDIT", "DEBIT"]

    # Both sides see it in their history; the payee's receipt hides the payer's security details.
    hist_b = client.get("/api/v1/wallet/transactions", headers=bob["h"]).json()["items"]
    assert hist_b[0]["direction"] == "CREDIT" and hist_b[0]["counterparty_display"] == "Alice B." and hist_b[0]["note"] == "Loyer"
    rb = client.get(f"/api/v1/transactions/{receipt['transaction_id']}/receipt", headers=bob["h"]).json()
    assert rb["direction"] == "CREDIT" and rb["security"] is None and rb["balance_after"] == "11500.00"


def test_step_up_is_single_use_and_bound_to_the_intent(client, ai, alice, bob, tmp_path) -> None:
    first = _transfer(client, alice, "+213770112233", "100").json()
    vid = _face(client, alice, first["intent_id"], tmp_path)
    assert client.post(f"/api/v1/transactions/intents/{first['intent_id']}/confirm", json={"verification_id": vid}, headers=alice["h"]).status_code == 200
    # Same verification for another intent of the same amount and recipient -> refused (bound to the intent id).
    second = _transfer(client, alice, "+213770112233", "100").json()
    r = client.post(f"/api/v1/transactions/intents/{second['intent_id']}/confirm", json={"verification_id": vid}, headers=alice["h"])
    assert r.status_code == 409 and r.json()["error"]["code"] in ("VERIFICATION_SESSION_ALREADY_CONSUMED", "VERIFICATION_PAYMENT_MISMATCH")
    # Confirming the completed intent again -> refused.
    again = client.post(f"/api/v1/transactions/intents/{first['intent_id']}/confirm", json={"verification_id": vid}, headers=alice["h"])
    assert again.status_code == 409 and again.json()["error"]["code"] == "INTENT_NOT_PENDING"


def test_rejected_face_verification_blocks_the_transfer(client, ai, alice, bob, db_session_factory, tmp_path) -> None:
    ai.status = "REJECTED"
    intent = _transfer(client, alice, "+213770112233", "100").json()
    vid = _face(client, alice, intent["intent_id"], tmp_path)
    r = client.post(f"/api/v1/transactions/intents/{intent['intent_id']}/confirm", json={"verification_id": vid}, headers=alice["h"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "VERIFICATION_NOT_APPROVED"
    assert _balance(db_session_factory, alice["id"]) == Decimal("10000.00")


def test_confirm_without_any_face_verification_is_refused(client, ai, alice, bob) -> None:
    intent = _transfer(client, alice, "+213770112233", "100").json()
    r = client.post(f"/api/v1/transactions/intents/{intent['intent_id']}/confirm", json={"verification_id": "pver_forged"}, headers=alice["h"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "VERIFICATION_SESSION_NOT_FOUND"


def test_another_users_intent_is_invisible(client, ai, alice, bob) -> None:
    intent = _transfer(client, alice, "+213770112233", "100").json()
    for path in ("", "/face-verification", "/cancel"):
        method = client.get if path == "" else client.post
        r = method(f"/api/v1/transactions/intents/{intent['intent_id']}{path}", headers=bob["h"])
        assert r.status_code == 404


@pytest.mark.parametrize("phone, code, status", [
    ("+213661234545", "SELF_TRANSFER_NOT_ALLOWED", 422),
    ("0550000000", "RECIPIENT_NOT_FOUND", 404),
    ("123456789", "INVALID_PHONE_NUMBER", 422),
])
def test_recipient_rules(client, ai, alice, phone, code, status) -> None:
    r = _transfer(client, alice, phone, "100")
    assert r.status_code == status and r.json()["error"]["code"] == code


def test_failed_phone_lookups_are_rate_limited(client, ai, alice, test_settings) -> None:
    for i in range(test_settings.recipient_lookup_max_failures_per_hour):
        assert _transfer(client, alice, f"05500000{i:02d}", "10").status_code == 404
    r = _transfer(client, alice, "+213770112233", "10")
    assert r.status_code == 429 and r.json()["error"]["code"] == "TOO_MANY_RECIPIENT_LOOKUPS"


# ------------------------------------------------------------------------------------------ risk policy


def test_high_value_needs_otp_in_addition_to_face(client, ai, alice, bob, db_session_factory, tmp_path, monkeypatch) -> None:
    with db_session_factory() as db:
        transaction_service.get_or_create_wallet(db, alice["id"])
        db.execute(Wallet.__table__.update().where(Wallet.owner_user_id == alice["id"]).values(balance=Decimal("90000.00")))
        db.commit()
    intent = _transfer(client, alice, "+213770112233", "60000").json()
    assert intent["required_factors"] == ["FACE_VERIFICATION", "OTP"] and "HIGH_VALUE" in intent["risk_flags"]
    vid = _face(client, alice, intent["intent_id"], tmp_path)
    url = f"/api/v1/transactions/intents/{intent['intent_id']}"
    r = client.post(f"{url}/confirm", json={"verification_id": vid}, headers=alice["h"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "OTP_REQUIRED"
    otp = client.post(f"{url}/otp", headers=alice["h"]).json()
    assert otp["delivery"] == "SIMULATED_DEV_CHANNEL" and len(otp["dev_code"]) == 6
    wrong = "000000" if otp["dev_code"] != "000000" else "111111"
    r = client.post(f"{url}/confirm", json={"verification_id": vid, "otp": wrong}, headers=alice["h"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "OTP_INVALID"
    r = client.post(f"{url}/confirm", json={"verification_id": vid, "otp": otp["dev_code"]}, headers=alice["h"])
    assert r.status_code == 200, r.text
    assert r.json()["security"]["factors"] == ["SESSION", "FACE_VERIFICATION", "OTP"] and r.json()["security"]["otp_verified"]


def test_otp_attempts_are_limited(client, ai, alice, bob, db_session_factory, test_settings, tmp_path) -> None:
    with db_session_factory() as db:
        transaction_service.get_or_create_wallet(db, alice["id"])
        db.execute(Wallet.__table__.update().where(Wallet.owner_user_id == alice["id"]).values(balance=Decimal("90000.00")))
        db.commit()
    intent = _transfer(client, alice, "+213770112233", "60000").json()
    url = f"/api/v1/transactions/intents/{intent['intent_id']}"
    vid = _face(client, alice, intent["intent_id"], tmp_path)
    code = client.post(f"{url}/otp", headers=alice["h"]).json()["dev_code"]
    wrong = "000000" if code != "000000" else "111111"
    codes = [client.post(f"{url}/confirm", json={"verification_id": vid, "otp": wrong}, headers=alice["h"]).json()["error"]["code"]
             for _ in range(test_settings.otp_max_attempts)]
    assert codes[-1] == "OTP_ATTEMPTS_EXCEEDED"
    assert client.get(url, headers=alice["h"]).json()["status"] == "REJECTED"


def test_otp_is_never_simulated_in_production(db_session_factory, alice, bob, tmp_path) -> None:
    prod = Settings(app_env="production", jwt_secret_key="x" * 40, qr_signing_key="q" * 40, biometric_storage_dir=tmp_path)
    with db_session_factory() as db:
        intent = TransactionIntent(
            id="txi_prod", owner_user_id=alice["id"], type="TRANSFER", amount=Decimal("60000.00"), currency="DZD",
            counterparty_kind="USER", counterparty_id=bob["id"], counterparty_display="Bob K.", required_factors=["FACE_VERIFICATION", "OTP"],
            risk_flags=["HIGH_VALUE"], status="PENDING", otp_attempts=0,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        db.add(intent)
        db.commit()
        with pytest.raises(Exception) as exc:
            transaction_service.issue_otp(db, "txi_prod", alice["id"], prod)
        assert getattr(exc.value, "code", None) == "OTP_DELIVERY_UNAVAILABLE"


@pytest.mark.parametrize("amount, code", [("250000", "AMOUNT_ABOVE_LIMIT"), ("10000.01", "INSUFFICIENT_BALANCE")])
def test_amount_limits(client, ai, alice, bob, amount, code) -> None:
    r = _transfer(client, alice, "+213770112233", amount)
    assert r.json()["error"]["code"] == code


def test_unenrolled_customer_cannot_start_a_transaction(client, ai, db_session_factory, test_settings, bob) -> None:
    carol = _customer(db_session_factory, test_settings, "Carol D", "+213550998877", enrolled=False)
    r = _transfer(client, carol, "+213770112233", "100")
    assert r.status_code == 409 and r.json()["error"]["code"] == "BIOMETRIC_NOT_ENROLLED"


def test_expired_intent_is_rejected(client, ai, alice, bob, db_session_factory, tmp_path) -> None:
    intent = _transfer(client, alice, "+213770112233", "100").json()
    with db_session_factory() as db:
        db.execute(TransactionIntent.__table__.update().where(TransactionIntent.id == intent["intent_id"])
                   .values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        db.commit()
    r = client.post(f"/api/v1/transactions/intents/{intent['intent_id']}/face-verification", headers=alice["h"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "INTENT_EXPIRED"


# ------------------------------------------------------------------------------------------ QR


def _merchant_qr(merchant: Merchant, cfg: Settings, amount: str | None = None) -> str:
    return transaction_service.merchant_qr(merchant, Decimal(amount) if amount else None, cfg=cfg)


def test_qr_payment_to_a_merchant_with_a_fixed_amount(client, ai, alice, merchant, db_session_factory, test_settings, tmp_path) -> None:
    qr = _merchant_qr(merchant, test_settings, "2500")
    intent = client.post("/api/v1/transactions/intents", json={"type": "QR_PAYMENT", "qr_payload": qr}, headers=alice["h"]).json()
    assert intent["amount"] == "2500.00" and intent["counterparty"]["display_name"] == "Supermarché El Amir"
    assert "FIXED_AMOUNT_QR" in intent["risk_flags"]
    mismatch = client.post("/api/v1/transactions/intents", json={"type": "QR_PAYMENT", "qr_payload": qr, "amount": "1"}, headers=alice["h"])
    assert mismatch.json()["error"]["code"] == "AMOUNT_MISMATCH"
    vid = _face(client, alice, intent["intent_id"], tmp_path)
    r = client.post(f"/api/v1/transactions/intents/{intent['intent_id']}/confirm", json={"verification_id": vid}, headers=alice["h"])
    assert r.status_code == 200 and r.json()["type"] == "QR_PAYMENT"
    assert _balance(db_session_factory, merchant.id) == Decimal("2500.00")  # merchant wallet starts empty


def test_tampered_forged_and_wrong_type_qr_codes_are_refused(client, ai, alice, merchant, test_settings) -> None:
    qr = _merchant_qr(merchant, test_settings, "2500")
    prefix, body, sig = qr.split(".")
    claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    claims["a"] = "1.00"  # attacker lowers the amount
    forged_body = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    other_key = Settings(app_env="development", qr_signing_key="another-bank-key-0123456789abcdefgh", biometric_storage_dir=test_settings.biometric_storage_dir)
    cases = [
        (f"{prefix}.{forged_body}.{sig}", "QR_SIGNATURE_INVALID"),
        (_merchant_qr(merchant, other_key, "2500"), "QR_SIGNATURE_INVALID"),
        ("BEA-DEMO:EL-AMIR:2500", "QR_INVALID"),
    ]
    for payload, code in cases:
        r = client.post("/api/v1/transactions/intents", json={"type": "QR_PAYMENT", "qr_payload": payload}, headers=alice["h"])
        assert r.status_code == 422 and r.json()["error"]["code"] == code, (payload, r.text)
    r = client.post("/api/v1/transactions/intents", json={"type": "TRANSFER", "qr_payload": qr, "amount": "10"}, headers=alice["h"])
    assert r.json()["error"]["code"] == "QR_TYPE_MISMATCH"


def test_personal_receive_qr_starts_a_transfer_and_expires(client, ai, alice, bob, test_settings, tmp_path, monkeypatch) -> None:
    q = client.get("/api/v1/wallet/qr", params={"amount": "300"}, headers=bob["h"]).json()
    assert q["display_name"] == "Bob K." and q["phone_masked"] == "+213 7•• •• 22 33" and q["amount"] == "300.00"
    r0 = client.post("/api/v1/transactions/intents", json={"type": "TRANSFER", "qr_payload": q["qr_payload"]}, headers=alice["h"])
    assert r0.status_code == 201, r0.text
    intent = r0.json()
    assert intent["amount"] == "300.00" and intent["counterparty"]["display_name"] == "Bob K."
    import app.security.qr_codes as qr_codes
    later = qr_codes.time.time() + test_settings.personal_qr_ttl_minutes * 60 + 1
    monkeypatch.setattr(qr_codes.time, "time", lambda: later)
    r = client.post("/api/v1/transactions/intents", json={"type": "TRANSFER", "qr_payload": q["qr_payload"]}, headers=alice["h"])
    assert r.json()["error"]["code"] == "QR_EXPIRED"


# ------------------------------------------------------------------------------------------ wallet & accounts


def test_wallet_consultation_requires_a_full_account_session(client, alice) -> None:
    assert client.get("/api/v1/wallet").status_code == 401
    assert client.get("/api/v1/wallet/transactions").status_code == 401
    r = client.get("/api/v1/wallet", headers=alice["h"])
    assert r.status_code == 200 and r.json()["balance"] == "10000.00"


def test_account_creation_stores_normalised_phone_and_name(db_session_factory, test_settings) -> None:
    from app.models.kyc_session import KYCSession
    from app.services.auth_service import create_account_for_onboarding

    with db_session_factory() as db:
        s = KYCSession(id="kyc_sess_t1", owner_user_id="onb_x", state="BIOMETRIC_APPROVED",
                       expires_at=datetime.now(timezone.utc) + timedelta(minutes=5))
        db.add(s)
        db.flush()
        user, _, _ = create_account_for_onboarding(
            db, s, {"first_name": "Yasmine", "last_name": "Kaci", "mobile": "0661 23 45 46"}, cfg=test_settings)
        assert user.phone_number == "+213661234546" and user.full_name == "Yasmine Kaci"
        db.commit()
        s2 = KYCSession(id="kyc_sess_t2", owner_user_id="onb_y", state="BIOMETRIC_APPROVED",
                        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5))
        db.add(s2)
        db.flush()
        with pytest.raises(Exception) as exc:
            create_account_for_onboarding(db, s2, {"mobile": "+213661234546"}, cfg=test_settings)
        assert getattr(exc.value, "code", None) == "PHONE_ALREADY_REGISTERED"


def test_qr_key_is_required_outside_dev(tmp_path) -> None:
    with pytest.raises(RuntimeError):
        Settings(app_env="production", biometric_storage_dir=tmp_path).resolve_qr_signing_key()
    dev = Settings(app_env="development", biometric_storage_dir=tmp_path)
    assert dev.resolve_qr_signing_key() == dev.resolve_qr_signing_key()  # persisted dev key, stable across calls


def test_account_pending_kyc_review_can_receive_but_not_send(client, ai, alice, bob, db_session_factory) -> None:
    """Accounts opened while the dossier is in MANUAL_REVIEW (kyc_badge PENDING_REVIEW) cannot move money out."""
    with db_session_factory() as db:
        db.execute(User.__table__.update().where(User.id == alice["id"]).values(kyc_badge="PENDING_REVIEW"))
        db.commit()
    r = _transfer(client, alice, "+213770112233", "100")
    assert r.status_code == 403 and r.json()["error"]["code"] == "KYC_REVIEW_PENDING"
    assert client.get("/api/v1/wallet/qr", headers=alice["h"]).status_code == 200  # receiving stays possible
    assert _transfer(client, bob, "+213661234545", "100").status_code == 201

