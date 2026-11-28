"""Tests for Milestone 3A/3C FastAPI KYC session management & security boundaries."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid

from sqlalchemy import select

from app.api.v1.kyc import get_verification_adapter
from app.models.audit_event import AuditEvent
from app.models.kyc_session import KYCSession
from app.schemas.kyc import ComponentCheckResult, VerificationOutcomeResponse


class _FakeApprovedAdapter:
    """Test-only adapter simulating an approved verification outcome."""

    def verify_session(self, session_id: str, document_metadata: dict, capture_metadata: dict) -> VerificationOutcomeResponse:
        return VerificationOutcomeResponse(
            verification_id=f"ver_{uuid.uuid4().hex[:8]}",
            overall_status="APPROVED",
            face_detection=ComponentCheckResult(status="PASS", measurable=True, score=0.95, detail="test"),
            image_quality=ComponentCheckResult(status="PASS", measurable=True, score=1.0, detail="test"),
            identity_similarity=ComponentCheckResult(status="PASS", measurable=True, score=0.85, detail="test"),
            passive_anti_spoofing=ComponentCheckResult(status="PASS", measurable=True, score=0.92, detail="test"),
            temporal_liveness=ComponentCheckResult(status="PASS", measurable=True, score=0.90, detail="test"),
            reason="TEST_APPROVED",
            executed_at=datetime.now(timezone.utc),
        )


def test_health_endpoint(client) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_session_creation_and_retrieval(client, auth_headers_a) -> None:
    create_res = client.post("/api/v1/kyc/sessions", json={"applicant_ref": "user_b"}, headers=auth_headers_a)
    assert create_res.status_code == 201
    data = create_res.json()
    assert data["state"] == "CREATED"
    # Ownership is always derived from authenticated user, never applicant_ref
    assert data["owner_user_id"] == "user_a"
    assert data["applicant_ref"] == "user_b"
    assert data["permitted_next_actions"] == ["submit_documents", "upload_document_image"]

    get_res = client.get(f"/api/v1/kyc/sessions/{data['session_id']}", headers=auth_headers_a)
    assert get_res.status_code == 200
    assert get_res.json()["session_id"] == data["session_id"]

    missing_res = client.get("/api/v1/kyc/sessions/kyc_sess_does_not_exist", headers=auth_headers_a)
    assert missing_res.status_code == 404


def test_real_adapter_liveness_unavailable_routes_to_manual_review_and_blocks_submit(
    client, auth_headers_a
) -> None:
    sid = client.post("/api/v1/kyc/sessions", json={}, headers=auth_headers_a).json()["session_id"]

    doc_res = client.post(
        f"/api/v1/kyc/sessions/{sid}/documents",
        json={
            "document_type": "national_id",
            "front_fixture_ref": "person_a_1",
            "back_fixture_ref": "person_a_1",
        },
        headers=auth_headers_a,
    )
    assert doc_res.status_code == 200
    assert doc_res.json()["state"] == "DOCUMENTS_SUBMITTED"

    cap_res = client.post(
        f"/api/v1/kyc/sessions/{sid}/captures",
        json={
            "selfie_with_id_ref": "person_a_2",
            "live_video_ref": "synthetic_live_3s",
            "video_duration_seconds": 3.5,
        },
        headers=auth_headers_a,
    )
    assert cap_res.status_code == 200
    assert cap_res.json()["state"] == "BIOMETRIC_PENDING"
    assert cap_res.json()["capture_metadata"]["liveness_verified"] is False

    ver_res = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a)
    assert ver_res.status_code == 200
    ver_body = ver_res.json()
    assert ver_body["state"] == "MANUAL_REVIEW"
    assert ver_body["verification_result"]["overall_status"] == "EVIDENCE_COLLECTED"
    assert ver_body["verification_result"]["passive_anti_spoofing"]["status"] == "UNAVAILABLE"
    assert ver_body["verification_result"]["temporal_liveness"]["status"] == "NOT_IMPLEMENTED"

    # main a1377ed7: a dossier held in MANUAL_REVIEW may be submitted (the account opens with a PENDING_REVIEW
    # badge), but the session itself stays in MANUAL_REVIEW until a staff decision.
    sub_res = client.post(
        f"/api/v1/kyc/sessions/{sid}/submit",
        json={"personal_information": {"city": "Algiers"}},
        headers=auth_headers_a,
    )
    assert sub_res.status_code == 200
    assert client.get(f"/api/v1/kyc/sessions/{sid}", headers=auth_headers_a).json()["state"] == "MANUAL_REVIEW"


def test_valid_full_flow_with_approved_adapter_and_audit_events(
    client, db_session_factory, auth_headers_a
) -> None:
    client.app.dependency_overrides[get_verification_adapter] = lambda: _FakeApprovedAdapter()

    sid = client.post("/api/v1/kyc/sessions", json={}, headers=auth_headers_a).json()["session_id"]
    client.post(
        f"/api/v1/kyc/sessions/{sid}/documents",
        json={
            "document_type": "national_id",
            "front_fixture_ref": "person_a_1",
            "back_fixture_ref": "person_a_1",
        },
        headers=auth_headers_a,
    )
    client.post(
        f"/api/v1/kyc/sessions/{sid}/captures",
        json={
            "selfie_with_id_ref": "person_a_2",
            "live_video_ref": "synthetic_live_4s",
            "video_duration_seconds": 4.0,
        },
        headers=auth_headers_a,
    )
    ver_res = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a)
    assert ver_res.status_code == 200
    assert ver_res.json()["state"] == "BIOMETRIC_APPROVED"

    sub_res = client.post(
        f"/api/v1/kyc/sessions/{sid}/submit",
        json={"personal_information": {"full_name": "Synth User"}},
        headers=auth_headers_a,
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["state"] == "SUBMITTED"
    assert sub_res.json()["dossier_id"].startswith("kyc_dos_")

    with db_session_factory() as db:
        events = db.scalars(select(AuditEvent).where(AuditEvent.session_id == sid).order_by(AuditEvent.created_at)).all()
        event_types = [e.event_type for e in events]
        assert event_types == [
            "SESSION_CREATED",
            "DOCUMENTS_SUBMITTED",
            "CAPTURES_SUBMITTED",
            "BIOMETRIC_VERIFICATION_RUN",
            "DOSSIER_SUBMITTED",
        ]


def test_invalid_state_transitions_and_submit_before_verification(client, auth_headers_a) -> None:
    sid = client.post("/api/v1/kyc/sessions", json={}, headers=auth_headers_a).json()["session_id"]

    r1 = client.post(
        f"/api/v1/kyc/sessions/{sid}/captures",
        json={"selfie_with_id_ref": "person_a_1", "live_video_ref": "vid", "video_duration_seconds": 3.0},
        headers=auth_headers_a,
    )
    assert r1.status_code == 409

    r2 = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a)
    assert r2.status_code == 409

    r3 = client.post(f"/api/v1/kyc/sessions/{sid}/submit", json={}, headers=auth_headers_a)
    assert r3.status_code == 409


def test_forgery_attempts_rejected(client, auth_headers_a) -> None:
    sid = client.post("/api/v1/kyc/sessions", json={}, headers=auth_headers_a).json()["session_id"]

    r1 = client.post("/api/v1/kyc/sessions", json={"state": "BIOMETRIC_APPROVED"}, headers=auth_headers_a)
    assert r1.status_code == 422

    r2 = client.post(
        f"/api/v1/kyc/sessions/{sid}/documents",
        json={
            "document_type": "national_id",
            "front_fixture_ref": "person_a_1",
            "back_fixture_ref": "person_a_1",
            "verified": True,
        },
        headers=auth_headers_a,
    )
    assert r2.status_code == 422


def test_session_expiration(client, db_session_factory, auth_headers_a) -> None:
    sid = client.post("/api/v1/kyc/sessions", json={}, headers=auth_headers_a).json()["session_id"]

    with db_session_factory() as db:
        row = db.get(KYCSession, sid)
        assert row is not None
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

    get_res = client.get(f"/api/v1/kyc/sessions/{sid}", headers=auth_headers_a)
    assert get_res.status_code == 200
    assert get_res.json()["state"] == "EXPIRED"

    mut_res = client.post(
        f"/api/v1/kyc/sessions/{sid}/documents",
        json={"document_type": "national_id", "front_fixture_ref": "person_a_1", "back_fixture_ref": "person_a_1"},
        headers=auth_headers_a,
    )
    assert mut_res.status_code == 410
    assert mut_res.json()["error"]["code"] == "SESSION_EXPIRED"


def test_custom_injected_kyc_session_ttl_is_respected(db_session_factory) -> None:
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.db.session import get_db
    from app.main import create_app

    custom_cfg = Settings(
        app_env="development",
        dev_auth_enabled=True,
        jwt_secret_key="test-only-ephemeral-signing-key-32bytes!",
        kyc_session_ttl_minutes=5,
    )
    custom_app = create_app(cfg=custom_cfg)

    def override_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    custom_app.dependency_overrides[get_db] = override_db
    with TestClient(custom_app) as c:
        tok = c.post("/api/v1/auth/dev-login", json={"user_id": "user_a"}).json()["access_token"]
        res = c.post("/api/v1/kyc/sessions", json={}, headers={"Authorization": f"Bearer {tok}"})
        assert res.status_code == 201
        body = res.json()
        created = datetime.fromisoformat(body["created_at"])
        expires = datetime.fromisoformat(body["expires_at"])
        assert expires - created == timedelta(minutes=5)


def _docs_submitted_session(client, headers) -> str:
    sid = client.post("/api/v1/kyc/sessions", json={}, headers=headers).json()["session_id"]
    res = client.post(f"/api/v1/kyc/sessions/{sid}/documents",
                      json={"document_type": "national_id", "front_fixture_ref": "person_a_1",
                            "back_fixture_ref": "person_a_1"}, headers=headers)
    assert res.json()["state"] == "DOCUMENTS_SUBMITTED"
    return sid


def test_skipping_the_face_check_is_refused_without_the_demo_switch(client, auth_headers_a) -> None:
    sid = _docs_submitted_session(client, auth_headers_a)
    res = client.post(f"/api/v1/kyc/sessions/{sid}/submit", json={"personal_information": {}}, headers=auth_headers_a)
    assert res.status_code == 409


def test_demo_switch_lets_the_app_skip_the_face_check_and_audits_it(client, auth_headers_a, db_session_factory) -> None:
    client.app.state.settings.demo_liveness_bypass = True  # the conftest settings run with app_env=development
    try:
        sid = _docs_submitted_session(client, auth_headers_a)
        res = client.post(f"/api/v1/kyc/sessions/{sid}/submit", json={"personal_information": {}}, headers=auth_headers_a)
        assert res.status_code == 200 and res.json()["biometric_enrolled"] is False
    finally:
        client.app.state.settings.demo_liveness_bypass = False
    with db_session_factory() as db:
        from app.models.audit_event import AuditEvent
        from sqlalchemy import select

        events = db.scalars(select(AuditEvent.event_type).where(AuditEvent.session_id == sid)).all()
    assert "DOSSIER_SUBMITTED_WITHOUT_FACE_CHECK_DEMO" in events

