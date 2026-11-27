"""Security boundary tests for JWT authentication, session ownership, and fixture gating."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
import jwt
from sqlalchemy import select

from backend.app.core.config import Settings
from backend.app.db.session import get_db
from backend.app.main import create_app
from backend.app.models.audit_event import AuditEvent
from backend.app.security.jwt import create_access_token


def test_authentication_rejects_missing_malformed_bad_sig_and_expired(
    client: TestClient, test_settings: Settings
) -> None:
    # Missing Authorization header -> 401
    assert client.post("/api/v1/kyc/sessions", json={}).status_code == 401
    assert client.get("/api/v1/kyc/sessions/kyc_sess_any").status_code == 401

    # Malformed token -> 401
    assert client.post("/api/v1/kyc/sessions", json={}, headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401

    # Invalid signature -> 401
    bad_sig = jwt.encode({"sub": "user_a"}, "wrong-secret-key-32-bytes-long!!", algorithm="HS256")
    assert client.post("/api/v1/kyc/sessions", json={}, headers={"Authorization": f"Bearer {bad_sig}"}).status_code == 401

    # Expired token -> 401
    expired, _ = create_access_token("user_a", cfg=test_settings, expires_delta=timedelta(seconds=-10))
    assert client.post("/api/v1/kyc/sessions", json={}, headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_dev_login_rejects_unknown_user_and_disabled_mode(db_session_factory) -> None:
    # Unknown user rejected
    cfg_enabled = Settings(dev_auth_enabled=True, jwt_secret_key="test-key-32-bytes-minimum-length!")
    app_en = create_app(cfg=cfg_enabled)
    with TestClient(app_en) as c:
        assert c.post("/api/v1/auth/dev-login", json={"user_id": "unknown_user"}).status_code == 401

    # Disabled in default/production config -> 404
    cfg_disabled = Settings(dev_auth_enabled=False, app_env="production", jwt_secret_key="prod-test-key-32-bytes-minimum!!")
    app_dis = create_app(cfg=cfg_disabled)
    with TestClient(app_dis) as c:
        assert c.post("/api/v1/auth/dev-login", json={"user_id": "user_a"}).status_code == 404


def test_cross_user_ownership_enforcement_and_audit_log(
    client: TestClient, db_session_factory, auth_headers_a, auth_headers_b
) -> None:
    # User A creates session
    sid = client.post("/api/v1/kyc/sessions", json={}, headers=auth_headers_a).json()["session_id"]

    # User B cannot read, submit documents, submit captures, verify, or submit User A's session
    assert client.get(f"/api/v1/kyc/sessions/{sid}", headers=auth_headers_b).status_code == 403
    assert client.post(
        f"/api/v1/kyc/sessions/{sid}/documents",
        json={"document_type": "national_id", "front_fixture_ref": "person_a_1", "back_fixture_ref": "person_a_1"},
        headers=auth_headers_b,
    ).status_code == 403
    assert client.post(
        f"/api/v1/kyc/sessions/{sid}/captures",
        json={"selfie_with_id_ref": "person_a_2", "live_video_ref": "vid", "video_duration_seconds": 3.0},
        headers=auth_headers_b,
    ).status_code == 403
    assert client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_b).status_code == 403
    assert client.post(f"/api/v1/kyc/sessions/{sid}/submit", json={}, headers=auth_headers_b).status_code == 403

    with db_session_factory() as db:
        unauth_events = db.scalars(
            select(AuditEvent).where(
                AuditEvent.session_id == sid,
                AuditEvent.event_type == "UNAUTHORIZED_ACCESS_ATTEMPT",
            )
        ).all()
        assert len(unauth_events) == 5


def test_fixtures_disabled_by_default_rejects_verification(db_session_factory) -> None:
    cfg = Settings(
        app_env="development",
        dev_auth_enabled=True,
        biometric_fixtures_enabled=False,
        jwt_secret_key="test-only-ephemeral-signing-key-32bytes!",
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
        tok = c.post("/api/v1/auth/dev-login", json={"user_id": "user_a"}).json()["access_token"]
        hdrs = {"Authorization": f"Bearer {tok}"}
        sid = c.post("/api/v1/kyc/sessions", json={}, headers=hdrs).json()["session_id"]
        c.post(
            f"/api/v1/kyc/sessions/{sid}/documents",
            json={"document_type": "national_id", "front_fixture_ref": "person_a_1", "back_fixture_ref": "person_a_1"},
            headers=hdrs,
        )
        c.post(
            f"/api/v1/kyc/sessions/{sid}/captures",
            json={"selfie_with_id_ref": "person_a_2", "live_video_ref": "vid", "video_duration_seconds": 3.0},
            headers=hdrs,
        )
        ver = c.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=hdrs).json()
        assert ver["state"] == "MANUAL_REVIEW"
        assert ver["verification_result"]["overall_status"] == "PROCESSING_ERROR"
        assert ver["verification_result"]["reason"] == "BIOMETRIC_FIXTURES_DISABLED"
