"""Staff portal insights (DEC-026): encrypted evidence, ABAC, dashboard, accounts, transactions, demo seed."""

from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import func, select

from app.core.config import Settings
from app.models.audit_event import AuditEvent
from app.models.evidence import BiometricEvidence
from app.models.kyc_session import KYCSession
from app.models.transaction import LedgerEntry, Transaction
from app.models.wallet import Wallet
from app.services import demo_seed, evidence_service, kyc_service
from tests.test_liveness_challenge import _static_video_bytes
from tests.test_staff_portal_api import _login_staff, _seed_staff
from tests.test_transactions import _face, _transfer, ai, alice, bob, test_settings  # noqa: F401 - pytest fixtures

_FIXTURES = Path(__file__).resolve().parents[2] / "data" / "synthetic"


def _staff(client, db_session_factory, role: str) -> dict:
    name = f"{role.lower()}_{np.random.randint(1_000_000)}"
    _, secret = _seed_staff(db_session_factory, name, "StrongPass!123", role)
    return {"Authorization": f"Bearer {_login_staff(client, name, 'StrongPass!123', secret)}"}


def _pay(client, alice, tmp_path) -> dict:
    intent = _transfer(client, alice, "+213770112233", "1500", note="Loyer").json()
    vid = _face(client, alice, intent["intent_id"], tmp_path)
    r = client.post(f"/api/v1/transactions/intents/{intent['intent_id']}/confirm", json={"verification_id": vid}, headers=alice["h"])
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------------------------------ evidence


def test_step_up_frame_is_kept_encrypted_and_served_to_authorised_staff(
    client, ai, alice, bob, db_session_factory, test_settings, tmp_path
) -> None:
    receipt = _pay(client, alice, tmp_path)
    sup = _staff(client, db_session_factory, "SUPERVISOR")
    detail = client.get(f"/api/v1/staff/transactions/{receipt['transaction_id']}", headers=sup).json()
    assert detail["transaction"]["payer_name"] == "Alice Benali" and detail["transaction"]["payee_name"] == "Bob K."
    assert [l["direction"] for l in detail["ledger"]] == ["DEBIT", "CREDIT"]
    assert detail["checks"]["face_match"]["status"] == "PASS" and detail["checks"]["face_match"]["score"] == 0.9
    frames = detail["evidence"]
    assert len(frames) == 1 and frames[0]["kind"] == "STEP_UP_FRAME"

    with db_session_factory() as db:
        row = db.get(BiometricEvidence, frames[0]["evidence_id"])
        raw = (Path(test_settings.biometric_storage_dir) / row.storage_key).read_bytes()
    assert not raw.startswith(b"\xff\xd8")  # encrypted at rest, not a JPEG on disk

    img = client.get(f"/api/v1/staff/evidence/{frames[0]['evidence_id']}", headers=sup)
    assert img.status_code == 200 and img.content.startswith(b"\xff\xd8")
    assert img.headers["cache-control"] == "no-store, private"
    with db_session_factory() as db:
        assert db.scalar(select(func.count(AuditEvent.id)).where(AuditEvent.event_type == "EVIDENCE_VIEWED")) == 1


def test_kyc_documents_and_live_frames_are_captured_before_deletion(db_session_factory, test_settings, tmp_path) -> None:
    media = Path(test_settings.biometric_storage_dir) / "kyc_sess_cap1"
    media.mkdir(parents=True)
    for side in ("front", "back"):
        shutil.copy(_FIXTURES / "person_a_1.jpg", media / f"{side}.jpg")
    video = media / "live.avi"
    video.write_bytes(_static_video_bytes(tmp_path))
    with db_session_factory() as db:
        s = KYCSession(id="kyc_sess_cap1", owner_user_id="onb_x", state="BIOMETRIC_APPROVED",
                       expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
                       document_media={"sides": {"front": "kyc_sess_cap1/front.jpg", "back": "kyc_sess_cap1/back.jpg"}},
                       liveness_challenge={"status": "VIDEO_RECEIVED", "storage_key": "kyc_sess_cap1/live.avi"})
        db.add(s)
        db.flush()
        kyc_service.purge_session_biometrics(s, test_settings)
        db.commit()
        kinds = sorted(r.kind for r in evidence_service.list_evidence(db, ["kyc_sess_cap1"]))
    assert kinds == ["ID_BACK", "ID_FRONT", "LIVE_FRAME", "LIVE_FRAME", "LIVE_FRAME"]
    assert not (media / "front.jpg").exists() and not video.exists()  # raw uploads still deleted


def test_capture_failure_never_blocks_and_is_harmless(db_session_factory, test_settings, tmp_path) -> None:
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"not a video at all")
    with db_session_factory() as db:
        n = evidence_service.capture_video_frames(db, subject_type="kyc_session", subject_id="kyc_sess_junk",
                                                  kind="LIVE_FRAME", video_path=junk, count=3, cfg=test_settings)
        assert n == 0


def test_expired_evidence_is_swept(client, ai, alice, bob, db_session_factory, test_settings, tmp_path) -> None:
    receipt = _pay(client, alice, tmp_path)
    sup = _staff(client, db_session_factory, "SUPERVISOR")
    eid = client.get(f"/api/v1/staff/transactions/{receipt['transaction_id']}", headers=sup).json()["evidence"][0]["evidence_id"]
    with db_session_factory() as db:
        row = db.get(BiometricEvidence, eid)
        path = Path(test_settings.biometric_storage_dir) / row.storage_key
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        assert evidence_service.sweep_expired_evidence(db, test_settings) == 1
    assert not path.exists()
    assert client.get(f"/api/v1/staff/evidence/{eid}", headers=sup).status_code == 404


def test_evidence_key_is_required_outside_dev(tmp_path) -> None:
    with pytest.raises(RuntimeError):
        Settings(app_env="production", biometric_storage_dir=tmp_path).resolve_evidence_key()


# ------------------------------------------------------------------------------------------ permissions


def test_role_permissions_on_new_views(client, ai, alice, bob, db_session_factory, tmp_path) -> None:
    receipt = _pay(client, alice, tmp_path)
    auditor = _staff(client, db_session_factory, "AUDITOR")
    reviewer = _staff(client, db_session_factory, "REVIEWER")
    txn = f"/api/v1/staff/transactions/{receipt['transaction_id']}"

    a = client.get(txn, headers=auditor).json()
    assert a["evidence"] is None and a["checks"]["face_match"]["score"] is None  # no evidence:read, no ai_scores:read
    assert client.get("/api/v1/staff/accounts", headers=auditor).status_code == 200
    assert client.get("/api/v1/staff/evidence", params={"subject_id": "pver_x"}, headers=auditor).status_code == 403

    assert client.get(txn, headers=reviewer).status_code == 403  # no transactions:read
    assert client.get("/api/v1/staff/accounts", headers=reviewer).status_code == 200
    assert client.get("/api/v1/staff/dashboard", headers=reviewer).json()["transactions"] is None
    assert client.get("/api/v1/staff/dashboard").status_code == 401


# ------------------------------------------------------------------------------------------ read models


def test_accounts_transactions_and_attempts_views(client, ai, alice, bob, db_session_factory, tmp_path) -> None:
    receipt = _pay(client, alice, tmp_path)
    _transfer(client, alice, "0550000000", "10")  # unknown number: lookup failure, no intent
    sup = _staff(client, db_session_factory, "SUPERVISOR")

    found = client.get("/api/v1/staff/accounts", params={"q": "Benali"}, headers=sup).json()
    assert found["total"] == 1 and found["items"][0]["phone_masked"] == "+213 6•• •• 45 45"
    detail = client.get(f"/api/v1/staff/accounts/{alice['id']}", headers=sup).json()
    assert detail["phone_number"] == "+213661234545" and detail["account"]["balance"] == "8500.00"
    assert detail["transactions"][0]["transaction_id"] == receipt["transaction_id"]
    assert [e["kind"] for e in detail["evidence"]] == ["STEP_UP_FRAME"]

    by_ref = client.get("/api/v1/staff/transactions", params={"q": receipt["reference"]}, headers=sup).json()
    assert by_ref["total"] == 1 and by_ref["volume"] == "1500.00"
    assert client.get("/api/v1/staff/transactions", params={"type": "QR_PAYMENT"}, headers=sup).json()["total"] == 0
    assert client.get("/api/v1/staff/transactions", params={"min_amount": "2000"}, headers=sup).json()["total"] == 0

    # An abandoned high-value intent shows up as an attempt.
    with db_session_factory() as db:
        db.execute(Wallet.__table__.update().where(Wallet.owner_user_id == alice["id"]).values(balance=Decimal("90000.00")))
        db.commit()
    big = _transfer(client, alice, "+213770112233", "60000").json()
    client.post(f"/api/v1/transactions/intents/{big['intent_id']}/cancel", headers=alice["h"])
    attempts = client.get("/api/v1/staff/transactions/attempts", headers=sup).json()["items"]
    assert attempts[0]["status"] == "CANCELLED" and "HIGH_VALUE" in attempts[0]["risk_flags"]


def test_demo_seed_is_consistent_labelled_and_purgeable(client, db_session_factory, test_settings) -> None:
    with db_session_factory() as db:
        summary = demo_seed.seed_demo(db, test_settings, customers=25, days=20, seed=3)
        assert summary["transactions"] > 20
        # Every wallet's last ledger line equals its balance (double entry is exact).
        for w in db.scalars(select(Wallet).where(Wallet.id.like("wal_demo_%"))):
            last = db.scalar(select(LedgerEntry.balance_after).where(LedgerEntry.wallet_id == w.id)
                             .order_by(LedgerEntry.created_at.desc(), LedgerEntry.id.desc()).limit(1))
            if last is not None:
                assert Decimal(str(last)) == Decimal(str(w.balance)), w.id
        total = sum(Decimal(str(w.balance)) for w in db.scalars(select(Wallet).where(Wallet.id.like("wal_demo_%"))))
        assert total == Decimal("10000.00") * 25  # money is moved, never created
        assert all(t.security.get("seeded") for t in db.scalars(select(Transaction)))
        from app.services.transaction_service import reference_code

        refs = [reference_code(t.id) for t in db.scalars(select(Transaction))]
        assert len(refs) == len(set(refs))  # receipt references are unique
        with pytest.raises(Exception) as exc:
            demo_seed.seed_demo(db, test_settings, customers=5)
        assert getattr(exc.value, "code", None) == "DEMO_ALREADY_SEEDED"

    sup = _staff(client, db_session_factory, "SUPERVISOR")
    dash = client.get("/api/v1/staff/dashboard", params={"days": 30}, headers=sup).json()
    assert dash["accounts"]["total"] == 25 and dash["transactions"]["count"] == summary["transactions"]
    assert dash["demo_rows"] > 0 and len(dash["kyc"]["started_per_day"]) == 30
    assert dash["kyc"]["manual_review_backlog"] == 4

    with db_session_factory() as db:
        demo_seed.purge_demo(db, test_settings)
        assert db.scalar(select(func.count(Transaction.id))) == 0
        assert db.scalar(select(func.count(Wallet.id))) == 0


def test_demo_seed_is_refused_in_production(db_session_factory, tmp_path) -> None:
    prod = Settings(app_env="production", jwt_secret_key="x" * 40, biometric_storage_dir=tmp_path)
    with db_session_factory() as db, pytest.raises(Exception) as exc:
        demo_seed.seed_demo(db, prod)
    assert getattr(exc.value, "code", None) == "DEMO_SEED_FORBIDDEN"


def test_demo_liveness_bypass_is_refused_outside_dev(tmp_path) -> None:
    """DEC-027: the onboarding fallback can never be switched on in production."""
    with pytest.raises(ValueError):
        Settings(app_env="production", demo_liveness_bypass=True, biometric_storage_dir=tmp_path)
    assert Settings(app_env="demo", demo_liveness_bypass=True, biometric_storage_dir=tmp_path).demo_liveness_bypass
    assert Settings(app_env="development", biometric_storage_dir=tmp_path).demo_liveness_bypass is False
