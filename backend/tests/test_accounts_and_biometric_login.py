"""Tests for Phase 2 (DEC-020): anonymous onboarding, account creation, and biometric head-turn login."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app
from app.models.biometric_template import BiometricTemplate
from app.models.user import User
from tests.test_design_connected_flow import _jpeg, _patched_challenge, _put_doc, _static_video_bytes, _upload


def _active_client(db_session_factory, storage_dir: Path, liveness_policy: str = "active_challenge") -> TestClient:
    cfg = Settings(
        app_env="development",
        dev_auth_enabled=True,
        biometric_fixtures_enabled=True,
        liveness_policy=liveness_policy,  # type: ignore[arg-type]
        biometric_storage_dir=storage_dir,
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
    return TestClient(app)


def test_anonymous_onboarding_token_isolated_creates_account_and_biometric_login_succeeds(
    db_session_factory, tmp_path: Path, monkeypatch
) -> None:
    storage_dir = tmp_path / "private_media"
    with _active_client(db_session_factory, storage_dir) as client:
        # 1. Obtain anonymous onboarding token
        onb_res = client.post("/api/v1/auth/onboarding-session")
        assert onb_res.status_code == 201
        onb_body = onb_res.json()
        assert onb_body["onboarding_id"].startswith("onb_")
        onb_headers = {"Authorization": f"Bearer {onb_body['access_token']}"}

        # Onboarding token MUST NOT access banking or profile endpoints
        assert client.get("/api/v1/wallet", headers=onb_headers).status_code == 403
        assert client.get("/api/v1/biometric/enrollment", headers=onb_headers).status_code == 403
        assert client.get("/api/v1/auth/me", headers=onb_headers).status_code == 403

        # 2. Complete KYC onboarding with uploaded documents + head-turn challenge
        sid = client.post("/api/v1/kyc/sessions", json={}, headers=onb_headers).json()["session_id"]
        assert _put_doc(client, onb_headers, sid, "front", _jpeg("person_a_1.jpg")).status_code == 200
        assert _put_doc(client, onb_headers, sid, "back", _jpeg("person_a_1.jpg")).status_code == 200
        ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=onb_headers).json()
        assert _upload(client, onb_headers, sid, ch["challenge_id"], _static_video_bytes(tmp_path)).status_code == 200

        _patched_challenge(monkeypatch, "PASS", "person_a_2.jpg")
        v = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=onb_headers)
        assert v.status_code == 200 and v.json()["state"] == "BIOMETRIC_APPROVED"

        # 3. Submit dossier -> creates User, Customer Number, Wallet (10000.00 DZD), and transfers template
        sub = client.post(
            f"/api/v1/kyc/sessions/{sid}/submit",
            json={"personal_information": {"email": "Amine@bea.dz", "full_name": "Amine Benali"}},
            headers=onb_headers,
        )
        assert sub.status_code == 200
        sub_body = sub.json()
        assert sub_body["state"] == "SUBMITTED"
        assert sub_body["biometric_enrolled"] is True
        assert sub_body["user_id"].startswith("usr_")
        assert sub_body["customer_number"].startswith("BEA-")
        assert sub_body["access_token"]

        acct_headers = {"Authorization": f"Bearer {sub_body['access_token']}"}
        assert client.get("/api/v1/wallet", headers=acct_headers).json()["balance"] == "10000.00"
        me = client.get("/api/v1/auth/me", headers=acct_headers)
        assert me.status_code == 200
        assert me.json()["email"] == "amine@bea.dz"
        assert me.json()["customer_number"] == sub_body["customer_number"]

        with db_session_factory() as db:
            tpl = db.scalar(select(BiometricTemplate).where(BiometricTemplate.owner_user_id == sub_body["user_id"]))
            assert tpl is not None and tpl.active is True

        # 4. Biometric login by email -> challenge -> upload video -> verify -> new JWT
        lch = client.post("/api/v1/auth/login/challenge", json={"identifier": "AMINE@bea.dz"})
        assert lch.status_code == 200
        lver_id = lch.json()["login_verification_id"]
        assert lch.json()["attempts_remaining"] == 3

        vid_bytes = _static_video_bytes(tmp_path)
        up = client.put(
            f"/api/v1/auth/login/{lver_id}/video",
            content=vid_bytes,
            headers={"Content-Type": "video/x-msvideo"},
        )
        assert up.status_code == 200

        lver = client.post("/api/v1/auth/login/verify", json={"login_verification_id": lver_id})
        assert lver.status_code == 200
        assert lver.json()["user_id"] == sub_body["user_id"]
        assert lver.json()["customer_number"] == sub_body["customer_number"]


def test_biometric_login_locks_after_3_failures(db_session_factory, tmp_path: Path, monkeypatch) -> None:
    storage_dir = tmp_path / "private_media"
    with _active_client(db_session_factory, storage_dir) as client:
        onb_headers = {"Authorization": f"Bearer {client.post('/api/v1/auth/onboarding-session').json()['access_token']}"}
        sid = client.post("/api/v1/kyc/sessions", json={}, headers=onb_headers).json()["session_id"]
        _put_doc(client, onb_headers, sid, "front", _jpeg("person_a_1.jpg"))
        _put_doc(client, onb_headers, sid, "back", _jpeg("person_a_1.jpg"))
        ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=onb_headers).json()
        _upload(client, onb_headers, sid, ch["challenge_id"], _static_video_bytes(tmp_path))
        _patched_challenge(monkeypatch, "PASS", "person_a_2.jpg")
        assert client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=onb_headers).json()["state"] == "BIOMETRIC_APPROVED"
        sub = client.post(
            f"/api/v1/kyc/sessions/{sid}/submit",
            json={"personal_information": {"email": "lock@bea.dz"}},
            headers=onb_headers,
        ).json()

        # 3 failed biometric login attempts with wrong person (person_b_1.jpg)
        _patched_challenge(monkeypatch, "PASS", "person_b_1.jpg")
        vid_bytes = _static_video_bytes(tmp_path)
        for idx in range(3):
            lch = client.post("/api/v1/auth/login/challenge", json={"identifier": sub["customer_number"]})
            assert lch.status_code == 200
            lver_id = lch.json()["login_verification_id"]
            assert client.put(
                f"/api/v1/auth/login/{lver_id}/video",
                content=vid_bytes,
                headers={"Content-Type": "video/x-msvideo"},
            ).status_code == 200
            res = client.post("/api/v1/auth/login/verify", json={"login_verification_id": lver_id})
            if idx < 2:
                assert res.status_code == 401
            else:
                assert res.status_code == 403
                assert res.json()["error"]["code"] == "ACCOUNT_LOCKED_REVERIFY"

        # Subsequent challenge request is blocked while locked
        locked_ch = client.post("/api/v1/auth/login/challenge", json={"identifier": "lock@bea.dz"})
        assert locked_ch.status_code == 403
        assert locked_ch.json()["error"]["code"] == "ACCOUNT_LOCKED_REVERIFY"

        with db_session_factory() as db:
            u = db.get(User, sub["user_id"])
            assert u is not None and u.status == "LOCKED" and u.failed_biometric_logins == 3
