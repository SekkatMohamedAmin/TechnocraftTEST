"""Tests for Phase 3 Staff Review Portal API (DEC-020)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.errors import BackendError
from app.models.kyc_session import KYCSession, KYCState
from app.models.user import User
from app.security.staff_crypto import compute_totp
from app.services.staff_service import seed_staff_user


def _seed_staff(db_session_factory, username: str, password: str, role: str) -> tuple[str, str]:
    with db_session_factory() as db:
        staff, secret = seed_staff_user(db, username=username, password=password, role=role)
        db.commit()
        return staff.id, secret


def _login_staff(client: TestClient, username: str, password: str, secret: str) -> str:
    res = client.post(
        "/api/v1/staff/login",
        json={
            "username": username,
            "password": password,
            "totp_code": compute_totp(secret),
        },
    )
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_staff_seeding_and_totp_login(client: TestClient, db_session_factory) -> None:
    staff_id, secret = _seed_staff(db_session_factory, "admin_one", "StrongPass!123", "ADMIN")
    assert staff_id.startswith("stf_")

    # Duplicate username must fail with 409
    with db_session_factory() as db:
        try:
            seed_staff_user(db, username="ADMIN_ONE", password="StrongPass!123", role="ADMIN")
            raise AssertionError("Expected duplicate staff username to raise BackendError")
        except BackendError as exc:
            assert exc.status_code == 409

    # Bad password -> 401
    bad_pw = client.post(
        "/api/v1/staff/login",
        json={"username": "admin_one", "password": "WrongPassword!", "totp_code": compute_totp(secret)},
    )
    assert bad_pw.status_code == 401

    # Bad TOTP -> 401
    bad_totp = client.post(
        "/api/v1/staff/login",
        json={"username": "admin_one", "password": "StrongPass!123", "totp_code": "000000"},
    )
    assert bad_totp.status_code == 401

    # Valid login -> 200 + /me profile
    token = _login_staff(client, "admin_one", "StrongPass!123", secret)
    me = client.get("/api/v1/staff/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    me_body = me.json()
    assert me_body["staff_id"] == staff_id
    assert me_body["username"] == "admin_one"
    assert me_body["role"] == "ADMIN"
    assert "staff:manage" in me_body["permissions"]


def test_staff_and_customer_jwt_isolation(client: TestClient, db_session_factory) -> None:
    _, secret = _seed_staff(db_session_factory, "rev_one", "StrongPass!123", "REVIEWER")
    staff_token = _login_staff(client, "rev_one", "StrongPass!123", secret)

    # Staff token must be rejected from customer endpoints
    wallet_res = client.get("/api/v1/wallet", headers={"Authorization": f"Bearer {staff_token}"})
    assert wallet_res.status_code == 403

    # Customer dev-login token must be rejected from staff endpoints
    cust_res = client.post("/api/v1/auth/dev-login", json={"user_id": "user_a"})
    assert cust_res.status_code == 200
    cust_token = cust_res.json()["access_token"]
    assert client.get("/api/v1/staff/me", headers={"Authorization": f"Bearer {cust_token}"}).status_code == 403
    assert client.get("/api/v1/staff/kyc/queue", headers={"Authorization": f"Bearer {cust_token}"}).status_code == 403

    # Onboarding token must also be rejected from staff endpoints
    onb_res = client.post("/api/v1/auth/onboarding-session")
    assert onb_res.status_code == 201
    onb_token = onb_res.json()["access_token"]
    assert client.get("/api/v1/staff/kyc/queue", headers={"Authorization": f"Bearer {onb_token}"}).status_code == 403


def test_staff_kyc_queue_sse_decision_and_admin_unlock(client: TestClient, db_session_factory) -> None:
    _, rev_secret = _seed_staff(db_session_factory, "reviewer_1", "StrongPass!123", "REVIEWER")
    _, adm_secret = _seed_staff(db_session_factory, "admin_1", "StrongPass!123", "ADMIN")
    rev_token = _login_staff(client, "reviewer_1", "StrongPass!123", rev_secret)
    adm_token = _login_staff(client, "admin_1", "StrongPass!123", adm_secret)

    now = datetime.now(timezone.utc)
    sess_approve_id = f"kyc_sess_{uuid.uuid4().hex[:12]}"
    sess_reject_id = f"kyc_sess_{uuid.uuid4().hex[:12]}"
    locked_user_id = f"usr_{uuid.uuid4().hex[:12]}"

    with db_session_factory() as db:
        db.add(
            KYCSession(
                id=sess_approve_id,
                owner_user_id="user_cust_1",
                state=KYCState.MANUAL_REVIEW.value,
                expires_at=now + timedelta(minutes=30),
                verification_result={"overall_status": "MANUAL_REVIEW", "reason": "QUALITY_REVIEW_REQUIRED"},
                pipeline_result={"decision": "MANUAL_REVIEW", "face_similarity": 0.44, "liveness_score": 0.88},
            )
        )
        db.add(
            KYCSession(
                id=sess_reject_id,
                owner_user_id="user_cust_2",
                state=KYCState.MANUAL_REVIEW.value,
                expires_at=now + timedelta(minutes=30),
                verification_result={"overall_status": "MANUAL_REVIEW", "reason": "QUALITY_REVIEW_REQUIRED"},
                pipeline_result={"decision": "MANUAL_REVIEW", "face_similarity": 0.12, "liveness_score": 0.30},
            )
        )
        db.add(
            User(
                id=locked_user_id,
                customer_number="BEA-99887766",
                email="locked@example.dz",
                full_name="Locked Customer",
                status="LOCKED_REVERIFY",
                failed_biometric_logins=3,
            )
        )
        db.commit()

    # Queue listing returns both MANUAL_REVIEW sessions
    q_res = client.get("/api/v1/staff/kyc/queue", headers={"Authorization": f"Bearer {rev_token}"})
    assert q_res.status_code == 200
    queued_ids = {item["session_id"] for item in q_res.json()}
    assert {sess_approve_id, sess_reject_id}.issubset(queued_ids)

    # Detail includes server-side pipeline_result
    detail_res = client.get(
        f"/api/v1/staff/kyc/sessions/{sess_approve_id}",
        headers={"Authorization": f"Bearer {rev_token}"},
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["pipeline_result"]["face_similarity"] == 0.44

    # SSE stream emits queue_update with once=true
    sse_res = client.get(
        "/api/v1/staff/kyc/queue/stream?state=MANUAL_REVIEW&once=true",
        headers={"Authorization": f"Bearer {rev_token}"},
    )
    assert sse_res.status_code == 200
    assert "text/event-stream" in sse_res.headers["content-type"]
    assert "event: queue_update" in sse_res.text
    assert sess_approve_id in sse_res.text

    # Reviewer approves first session
    approve_res = client.post(
        f"/api/v1/staff/kyc/sessions/{sess_approve_id}/decision",
        headers={"Authorization": f"Bearer {rev_token}"},
        json={"decision": "APPROVE", "note": "Verified clear ID and selfie match"},
    )
    assert approve_res.status_code == 200, approve_res.text
    assert approve_res.json()["state"] == "BIOMETRIC_APPROVED"

    # Re-deciding an already-decided session fails with 409
    again_res = client.post(
        f"/api/v1/staff/kyc/sessions/{sess_approve_id}/decision",
        headers={"Authorization": f"Bearer {adm_token}"},
        json={"decision": "REJECT", "note": "Too late"},
    )
    assert again_res.status_code == 409

    # Admin rejects second session
    reject_res = client.post(
        f"/api/v1/staff/kyc/sessions/{sess_reject_id}/decision",
        headers={"Authorization": f"Bearer {adm_token}"},
        json={"decision": "REJECT", "note": "Document face mismatch"},
    )
    assert reject_res.status_code == 200
    assert reject_res.json()["state"] == "BIOMETRIC_REJECTED"

    # Audit events include staff decisions
    audit_res = client.get("/api/v1/staff/audit/events?limit=20", headers={"Authorization": f"Bearer {rev_token}"})
    assert audit_res.status_code == 200
    event_types = {ev["event_type"] for ev in audit_res.json()}
    assert "STAFF_KYC_APPROVED" in event_types
    assert "STAFF_KYC_REJECTED" in event_types

    # Reviewer cannot unlock customer account (403); Admin can (200)
    rev_unlock = client.post(
        f"/api/v1/staff/users/{locked_user_id}/unlock",
        headers={"Authorization": f"Bearer {rev_token}"},
    )
    assert rev_unlock.status_code == 403

    adm_unlock = client.post(
        f"/api/v1/staff/users/{locked_user_id}/unlock",
        headers={"Authorization": f"Bearer {adm_token}"},
    )
    assert adm_unlock.status_code == 200
    assert adm_unlock.json() == {"user_id": locked_user_id, "status": "ACTIVE"}

    with db_session_factory() as db:
        unlocked = db.get(User, locked_user_id)
        assert unlocked is not None
        assert unlocked.status == "ACTIVE"
        assert unlocked.failed_biometric_logins == 0


def test_route_rejections_to_manual_review(db_session_factory, monkeypatch) -> None:
    from app.core.config import Settings
    from app.db.session import get_db
    from app.main import create_app
    from app.schemas.kyc import ComponentCheckResult, VerificationOutcomeResponse

    cfg = Settings(
        app_env="development",
        dev_auth_enabled=True,
        biometric_fixtures_enabled=True,
        jwt_secret_key="test-only-ephemeral-signing-key-32bytes!",
        liveness_policy="active_challenge",
        route_rejections_to_manual_review=True,
    )
    app = create_app(cfg=cfg)

    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        _, rev_secret = _seed_staff(db_session_factory, "rev_reject_route", "StrongPass!123", "REVIEWER")
        rev_token = _login_staff(c, "rev_reject_route", "StrongPass!123", rev_secret)

        onb = c.post("/api/v1/auth/onboarding-session")
        assert onb.status_code == 201
        headers = {"Authorization": f"Bearer {onb.json()['access_token']}"}
        sess = c.post("/api/v1/kyc/sessions", json={}, headers=headers)
        sid = sess.json()["session_id"]

        docs = c.post(
            f"/api/v1/kyc/sessions/{sid}/documents",
            json={"document_type": "national_id", "front_fixture_ref": "person_a_1", "back_fixture_ref": "person_a_1"},
            headers=headers,
        )
        assert docs.status_code == 200
        cap = c.post(
            f"/api/v1/kyc/sessions/{sid}/captures",
            json={
                "selfie_with_id_ref": "person_b_1",
                "live_video_ref": "synthetic_live_3s",
                "video_duration_seconds": 3.5,
                "capture_source": "synthetic_fixture",
            },
            headers=headers,
        )
        assert cap.status_code == 200

        def fake_verify(**kwargs):
            chk_pass = ComponentCheckResult(status="PASS", measurable=True, score=0.95, detail="ok")
            chk_fail = ComponentCheckResult(status="FAIL", measurable=True, score=0.10, detail="mismatch")
            out = VerificationOutcomeResponse(
                verification_id="ver_test_reject",
                overall_status="REJECTED",
                face_detection=chk_pass,
                image_quality=chk_pass,
                identity_similarity=chk_fail,
                passive_anti_spoofing=chk_pass,
                temporal_liveness=chk_pass,
                reason="IDENTITY_MISMATCH",
                ai_latency_ms=10.0,
                executed_at=datetime.now(timezone.utc),
            )
            out.pipeline_result = {"decision": "FACE_MISMATCH", "face_similarity": 0.10}
            return out

        monkeypatch.setattr(app.state.verification_adapter, "verify_session", fake_verify)
        ver = c.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=headers)
        assert ver.status_code == 200
        assert ver.json()["state"] == "MANUAL_REVIEW"

        q = c.get("/api/v1/staff/kyc/queue", headers={"Authorization": f"Bearer {rev_token}"})
        assert q.status_code == 200
        assert any(item["session_id"] == sid for item in q.json())


def test_staff_abac_agent_creation_search_sort_and_telemetry(client: TestClient, db_session_factory) -> None:
    _, adm_secret = _seed_staff(db_session_factory, "adm_abac", "StrongPass!123", "ADMIN")
    adm_token = _login_staff(client, "adm_abac", "StrongPass!123", adm_secret)

    # Admin provisions an AUDITOR with clearance 1 and no ai_scores:read / kyc:decide / staff:manage
    create_res = client.post(
        "/api/v1/staff/agents",
        headers={"Authorization": f"Bearer {adm_token}"},
        json={
            "username": "auditor_1",
            "password": "StrongPass!123",
            "role": "AUDITOR",
            "department": "COMPLIANCE",
            "wilaya_scope": "Alger",
            "clearance_level": 1,
        },
    )
    assert create_res.status_code == 201, create_res.text
    auditor_data = create_res.json()
    auditor_token = _login_staff(client, "auditor_1", "StrongPass!123", auditor_data["totp_secret"])

    now = datetime.now(timezone.utc)
    s_high = f"kyc_sess_{uuid.uuid4().hex[:12]}"
    s_low = f"kyc_sess_{uuid.uuid4().hex[:12]}"
    with db_session_factory() as db:
        db.add(
            KYCSession(
                id=s_high,
                owner_user_id="usr_a",
                state=KYCState.MANUAL_REVIEW.value,
                expires_at=now + timedelta(minutes=30),
                document_metadata={"document_type": "passport"},
                pipeline_result={"decision": "MANUAL_REVIEW", "face_similarity": 0.72, "reason": "QUALITY_REVIEW_REQUIRED"},
            )
        )
        db.add(
            KYCSession(
                id=s_low,
                owner_user_id="usr_b",
                state=KYCState.MANUAL_REVIEW.value,
                expires_at=now + timedelta(minutes=30),
                document_metadata={"document_type": "national_id"},
                pipeline_result={"decision": "FACE_MISMATCH", "face_similarity": 0.15, "reason": "IDENTITY_MISMATCH"},
            )
        )
        db.commit()

    # Admin search, filter, and sort by face_similarity desc
    q_sorted = client.get(
        "/api/v1/staff/kyc/queue?state=MANUAL_REVIEW&sort_by=face_similarity&sort_dir=desc",
        headers={"Authorization": f"Bearer {adm_token}"},
    )
    assert q_sorted.status_code == 200
    items = q_sorted.json()
    assert items[0]["session_id"] == s_high
    assert items[1]["session_id"] == s_low

    q_filtered = client.get(
        "/api/v1/staff/kyc/queue?state=ALL&document_type=passport&min_similarity=0.5",
        headers={"Authorization": f"Bearer {adm_token}"},
    )
    assert q_filtered.status_code == 200
    assert [i["session_id"] for i in q_filtered.json()] == [s_high]

    # ABAC: AUDITOR cannot see pipeline_result, decide KYC, or manage agents
    aud_detail = client.get(
        f"/api/v1/staff/kyc/sessions/{s_high}",
        headers={"Authorization": f"Bearer {auditor_token}"},
    )
    assert aud_detail.status_code == 200
    assert aud_detail.json()["pipeline_result"] is None

    assert (
        client.post(
            f"/api/v1/staff/kyc/sessions/{s_high}/decision",
            headers={"Authorization": f"Bearer {auditor_token}"},
            json={"decision": "APPROVE", "note": "Should be forbidden"},
        ).status_code
        == 403
    )
    assert (
        client.get("/api/v1/staff/agents", headers={"Authorization": f"Bearer {auditor_token}"}).status_code == 403
    )

    # Telemetry summary + SSE stream + logins list
    summary = client.get("/api/v1/staff/telemetry/summary", headers={"Authorization": f"Bearer {adm_token}"})
    assert summary.status_code == 200
    assert summary.json()["manual_review_count"] >= 2

    sse = client.get("/api/v1/staff/telemetry/stream?once=true", headers={"Authorization": f"Bearer {adm_token}"})
    assert sse.status_code == 200
    assert "event: telemetry_update" in sse.text
    assert s_high in sse.text

    logins = client.get("/api/v1/staff/logins", headers={"Authorization": f"Bearer {adm_token}"})
    assert logins.status_code == 200

    # Admin disables auditor -> auditor token is rejected
    patch_res = client.patch(
        f"/api/v1/staff/agents/{auditor_data['staff_id']}",
        headers={"Authorization": f"Bearer {adm_token}"},
        json={"active": False},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["active"] is False
    assert (
        client.get("/api/v1/staff/me", headers={"Authorization": f"Bearer {auditor_token}"}).status_code == 401
    )
