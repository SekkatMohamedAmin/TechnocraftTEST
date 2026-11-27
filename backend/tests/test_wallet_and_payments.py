"""Tests for Milestone 3D: Wallet, Payment Authorization Gate, Atomicity & Double-Spend."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.v1.payments import get_payment_policy
from app.core.config import Settings
from app.models.audit_event import AuditEvent
from app.models.kyc_session import KYCSession
from app.models.payment import Payment
from app.models.wallet import Wallet
from app.services.payment_policy import PolicyDecision


class _TestEligiblePolicy:
    """Test-only internal policy stub simulating a future liveness-cleared verification."""

    def evaluate(self, actor_user_id: str, session, cfg: Settings) -> PolicyDecision:
        if session is None:
            return PolicyDecision(False, "VERIFICATION_SESSION_NOT_FOUND", 404, "PAYMENT_INVALID_VERIFICATION")
        if session.owner_user_id != actor_user_id:
            return PolicyDecision(False, "VERIFICATION_OWNERSHIP_VIOLATION", 403, "PAYMENT_VERIFICATION_OWNERSHIP_VIOLATION")
        return PolicyDecision(True, "PAYMENT_AUTHORIZED", 200, "PAYMENT_AUTHORIZATION_SUCCEEDED")


def _create_verified_session(client: TestClient, headers: dict[str, str], front: str = "person_a_1", selfie: str = "person_a_1") -> str:
    sid = client.post("/api/v1/kyc/sessions", json={}, headers=headers).json()["session_id"]
    client.post(
        f"/api/v1/kyc/sessions/{sid}/documents",
        json={"document_type": "national_id", "front_fixture_ref": front, "back_fixture_ref": front},
        headers=headers,
    )
    client.post(
        f"/api/v1/kyc/sessions/{sid}/captures",
        json={"selfie_with_id_ref": selfie, "live_video_ref": "vid", "video_duration_seconds": 3.5},
        headers=headers,
    )
    r = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=headers)
    assert r.status_code == 200
    return sid


def test_unauthenticated_wallet_and_payment_rejected(client: TestClient) -> None:
    assert client.get("/api/v1/wallet").status_code == 401
    assert (
        client.post(
            "/api/v1/payments/authorize",
            json={
                "amount": "100.00",
                "currency": "DZD",
                "recipient_reference": "merchant_demo_01",
                "verification_session_id": "kyc_sess_123",
            },
        ).status_code
        == 401
    )


def test_wallet_isolation_and_minimal_exposure(client: TestClient, auth_headers_a, auth_headers_b) -> None:
    wa = client.get("/api/v1/wallet", headers=auth_headers_a)
    wb = client.get("/api/v1/wallet", headers=auth_headers_b)
    assert wa.status_code == 200 and wb.status_code == 200
    body_a = wa.json()
    assert body_a == {"currency": "DZD", "balance": "10000.00", "status": "ACTIVE"}
    assert "owner_user_id" not in body_a
    assert "id" not in body_a


def test_high_similarity_manual_review_blocks_payment_authorization(
    client: TestClient, db_session_factory, auth_headers_a
) -> None:
    # Self-match gives cosine similarity > 0.99, but PAD is UNAVAILABLE -> MUST reject payment
    sid = _create_verified_session(client, auth_headers_a, "person_a_1", "person_a_1")
    res = client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "250.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid,
        },
        headers=auth_headers_a,
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "BIOMETRIC_VERIFICATION_INSUFFICIENT"

    # Balance must remain untouched
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "10000.00"

    with db_session_factory() as db:
        events = db.scalars(select(AuditEvent).where(AuditEvent.session_id == sid)).all()
        assert any(e.event_type == "PAYMENT_BIOMETRIC_BLOCKED" for e in events)


def test_payment_input_validation_and_forgery_rejection(client: TestClient, auth_headers_a) -> None:
    sid = _create_verified_session(client, auth_headers_a)

    for bad_amount in ("0", "-10.00", "12.345", "not-a-number"):
        r = client.post(
            "/api/v1/payments/authorize",
            json={
                "amount": bad_amount,
                "currency": "DZD",
                "recipient_reference": "merchant_demo_01",
                "verification_session_id": sid,
            },
            headers=auth_headers_a,
        )
        assert r.status_code == 422

    # Unsupported currency
    r_curr = client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "50.00",
            "currency": "USD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid,
        },
        headers=auth_headers_a,
    )
    assert r_curr.status_code == 422

    # Forged client fields
    for extra in (
        {"biometric_approved": True},
        {"authorized": True},
        {"payer_user_id": "user_b"},
        {"wallet_owner_id": "user_b"},
    ):
        payload = {
            "amount": "50.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid,
            **extra,
        }
        assert client.post("/api/v1/payments/authorize", json=payload, headers=auth_headers_a).status_code == 422


def test_cross_user_verification_ownership_and_freshness(
    client: TestClient, db_session_factory, auth_headers_a, auth_headers_b
) -> None:
    sid_b = _create_verified_session(client, auth_headers_b)

    # User A cannot use User B's verification session
    r_cross = client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "100.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid_b,
        },
        headers=auth_headers_a,
    )
    assert r_cross.status_code == 403
    assert r_cross.json()["error"]["code"] == "VERIFICATION_OWNERSHIP_VIOLATION"

    # Stale verification (> 10 minutes old) rejected
    sid_a = _create_verified_session(client, auth_headers_a)
    with db_session_factory() as db:
        row = db.get(KYCSession, sid_a)
        assert row is not None and row.verification_result is not None
        stale_vr = dict(row.verification_result)
        stale_vr["executed_at"] = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
        row.verification_result = stale_vr
        db.commit()

    r_stale = client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "100.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid_a,
        },
        headers=auth_headers_a,
    )
    assert r_stale.status_code == 409
    assert r_stale.json()["error"]["code"] == "VERIFICATION_EXPIRED_STALE"


def test_atomic_debit_insufficient_balance_and_double_spend_protection(
    client: TestClient, db_session_factory, auth_headers_a
) -> None:
    # Override policy internally in test to exercise the atomic debit & double-spend path
    client.app.dependency_overrides[get_payment_policy] = lambda: _TestEligiblePolicy()
    sid = _create_verified_session(client, auth_headers_a)

    # Set balance to exactly 1000.00
    client.get("/api/v1/wallet", headers=auth_headers_a)
    with db_session_factory() as db:
        w = db.scalar(select(Wallet).where(Wallet.owner_user_id == "user_a"))
        assert w is not None
        w.balance = Decimal("1000.00")
        db.commit()

    # Concurrent double-spend attempt: two 700.00 payments on 1000.00 balance
    def attempt_pay() -> int:
        res = client.post(
            "/api/v1/payments/authorize",
            json={
                "amount": "700.00",
                "currency": "DZD",
                "recipient_reference": "merchant_demo_01",
                "verification_session_id": sid,
            },
            headers=auth_headers_a,
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda _: attempt_pay(), range(2)))

    assert sorted(statuses) == [200, 409]
    bal = client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"]
    assert bal == "300.00"

    with db_session_factory() as db:
        auth_payments = db.scalars(
            select(Payment).where(Payment.payer_user_id == "user_a", Payment.status == "AUTHORIZED")
        ).all()
        assert len(auth_payments) == 1


def test_verification_session_replay_protection_and_non_consumption_rules(
    client: TestClient, db_session_factory, auth_headers_a, auth_headers_b
) -> None:
    # 1. Default policy rejection (BIOMETRIC_VERIFICATION_INSUFFICIENT) does NOT consume session
    sid_1 = _create_verified_session(client, auth_headers_a)
    r_blocked = client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "100.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid_1,
        },
        headers=auth_headers_a,
    )
    assert r_blocked.status_code == 409
    assert r_blocked.json()["error"]["code"] == "BIOMETRIC_VERIFICATION_INSUFFICIENT"
    with db_session_factory() as db:
        row = db.get(KYCSession, sid_1)
        assert row is not None and row.payment_consumed_at is None

    # Enable test-only eligible policy to exercise consumption & replay paths
    client.app.dependency_overrides[get_payment_policy] = lambda: _TestEligiblePolicy()

    # 2. Cross-user attempt does NOT consume owner's session
    r_cross = client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "100.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid_1,
        },
        headers=auth_headers_b,
    )
    assert r_cross.status_code == 403
    with db_session_factory() as db:
        row = db.get(KYCSession, sid_1)
        assert row is not None and row.payment_consumed_at is None

    # 3. Insufficient balance does NOT consume the verification session
    r_insuff = client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "50000.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid_1,
        },
        headers=auth_headers_a,
    )
    assert r_insuff.status_code == 409
    assert r_insuff.json()["error"]["code"] == "INSUFFICIENT_BALANCE"
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "10000.00"
    with db_session_factory() as db:
        row = db.get(KYCSession, sid_1)
        assert row is not None and row.payment_consumed_at is None

    # 4. First valid payment consumes sid_1; second payment with sid_1 is rejected as replay
    r_ok = client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "250.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid_1,
        },
        headers=auth_headers_a,
    )
    assert r_ok.status_code == 200
    pay_id = r_ok.json()["payment_id"]
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "9750.00"
    with db_session_factory() as db:
        row = db.get(KYCSession, sid_1)
        assert row is not None and row.payment_consumed_at is not None
        assert row.payment_consumed_by_payment_id == pay_id

    r_replay = client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "100.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid_1,
        },
        headers=auth_headers_a,
    )
    assert r_replay.status_code == 409
    assert r_replay.json()["error"]["code"] == "VERIFICATION_SESSION_ALREADY_CONSUMED"
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "9750.00"
    with db_session_factory() as db:
        events = db.scalars(select(AuditEvent).where(AuditEvent.session_id == sid_1)).all()
        assert any(e.event_type == "PAYMENT_VERIFICATION_REPLAY_BLOCKED" for e in events)

    # 5. A fresh verification session (sid_2) remains independently usable
    sid_2 = _create_verified_session(client, auth_headers_a)
    r_ok_2 = client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "150.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_02",
            "verification_session_id": sid_2,
        },
        headers=auth_headers_a,
    )
    assert r_ok_2.status_code == 200
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "9600.00"


def test_concurrent_replay_same_session_with_sufficient_balance_allows_only_one(
    client: TestClient, db_session_factory, auth_headers_a
) -> None:
    client.app.dependency_overrides[get_payment_policy] = lambda: _TestEligiblePolicy()
    sid = _create_verified_session(client, auth_headers_a)

    # Balance 10000.00 is plenty for both 100.00 payments; only replay protection stops the second
    def attempt_pay() -> int:
        res = client.post(
            "/api/v1/payments/authorize",
            json={
                "amount": "100.00",
                "currency": "DZD",
                "recipient_reference": "merchant_demo_01",
                "verification_session_id": sid,
            },
            headers=auth_headers_a,
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda _: attempt_pay(), range(2)))

    assert sorted(statuses) == [200, 409]
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "9900.00"
    with db_session_factory() as db:
        auth_payments = db.scalars(
            select(Payment).where(Payment.verification_session_id == sid, Payment.status == "AUTHORIZED")
        ).all()
        assert len(auth_payments) == 1
