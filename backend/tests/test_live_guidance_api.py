"""Backend tests for real-time AI live guidance (REST + WebSocket)."""

from __future__ import annotations

import base64
from pathlib import Path

from fastapi.testclient import TestClient


_SYNTHETIC_FACE = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "person_a_1.jpg"


def test_live_guidance_rest_and_websocket(client: TestClient) -> None:
    onb = client.post("/api/v1/auth/onboarding-session")
    assert onb.status_code == 201
    token = onb.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    sess = client.post("/api/v1/kyc/sessions", json={}, headers=headers)
    assert sess.status_code == 201
    sid = sess.json()["session_id"]

    jpg_bytes = _SYNTHETIC_FACE.read_bytes()

    # REST single-frame guidance on real face image
    res = client.post(
        f"/api/v1/kyc/sessions/{sid}/liveness/guide?target_step=CENTER",
        content=jpg_bytes,
        headers={**headers, "Content-Type": "image/jpeg"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["face_detected"] is True
    assert body["face_count"] == 1
    assert body["target_step"] == "CENTER"
    assert isinstance(body["message"], str) and body["message"]

    # Empty/corrupt bytes -> graceful NO_FACE guidance
    bad_res = client.post(
        f"/api/v1/kyc/sessions/{sid}/liveness/guide?target_step=LEFT",
        content=b"not-an-image",
        headers={**headers, "Content-Type": "image/jpeg"},
    )
    assert bad_res.status_code == 200
    assert bad_res.json()["face_detected"] is False
    assert bad_res.json()["hint"] == "NO_FACE"

    # WebSocket streaming guidance (JSON + binary STEP: header frame)
    with client.websocket_connect(f"/api/v1/kyc/sessions/{sid}/liveness/guide?token={token}") as ws:
        ws.send_json({"target_step": "CENTER", "image_base64": base64.b64encode(jpg_bytes).decode("ascii")})
        ws_msg = ws.receive_json()
        assert ws_msg["face_detected"] is True
        assert ws_msg["target_step"] == "CENTER"
        assert "pose_progress" in ws_msg

        ws.send_bytes(b"STEP:LEFT\n" + jpg_bytes)
        ws_bin = ws.receive_json()
        assert ws_bin["face_detected"] is True
        assert ws_bin["target_step"] == "LEFT"


def test_live_guidance_for_biometric_login_and_payment(
    client: TestClient, db_session_factory, test_settings
) -> None:
    from datetime import datetime, timedelta, timezone
    import numpy as np
    from app.models.biometric_template import BiometricTemplate
    from app.models.user import User

    now = datetime.now(timezone.utc)
    with db_session_factory() as db_session:
        user = User(
            id="usr_guide_test",
            customer_number="BEA-GUIDE001",
            email="guide@bea.test",
            full_name="Guide Tester",
            status="ACTIVE",
            failed_biometric_logins=0,
            created_at=now,
            updated_at=now,
        )
        db_session.add(user)
        db_session.flush()
        tpl = BiometricTemplate(
            id="tpl_guide_1",
            owner_user_id=user.id,
            source_session_id="kyc_dummy",
            model="sface_2021dec",
            embedding=np.ones(128, dtype=np.float32).tobytes(),
            active=True,
            created_at=now,
        )
        db_session.add(tpl)
        db_session.commit()

    jpg_bytes = _SYNTHETIC_FACE.read_bytes()

    # 1. Biometric login guidance (POST + WS)
    ch = client.post("/api/v1/auth/login/challenge", json={"identifier": "BEA-GUIDE001"})
    assert ch.status_code == 200, ch.text
    lver_id = ch.json()["login_verification_id"]

    res_login = client.post(
        f"/api/v1/auth/login/{lver_id}/guide?target_step=CENTER",
        content=jpg_bytes,
        headers={"Content-Type": "image/jpeg"},
    )
    assert res_login.status_code == 200, res_login.text
    assert res_login.json()["face_detected"] is True

    with client.websocket_connect(f"/api/v1/auth/login/{lver_id}/guide") as ws:
        ws.send_bytes(b"STEP:RIGHT\n" + jpg_bytes)
        msg = ws.receive_json()
        assert msg["target_step"] == "RIGHT"
        assert msg["face_detected"] is True

    # Unknown login challenge -> 404
    missing_login = client.post(
        "/api/v1/auth/login/lver_missing/guide?target_step=CENTER",
        content=jpg_bytes,
        headers={"Content-Type": "image/jpeg"},
    )
    assert missing_login.status_code == 404

    # 2. Payment step-up guidance (authenticated account JWT + ownership)
    from app.security.jwt import create_access_token

    token, _ = create_access_token("usr_guide_test", cfg=test_settings)
    other_token, _ = create_access_token("usr_other_user", cfg=test_settings)
    p_headers = {"Authorization": f"Bearer {token}"}

    pver_res = client.post(
        "/api/v1/payments/verifications",
        json={"amount": "1500.00", "currency": "DZD", "recipient_reference": "QR:Merchant"},
        headers=p_headers,
    )
    assert pver_res.status_code == 201, pver_res.text
    pver_id = pver_res.json()["verification_id"]

    res_pay = client.post(
        f"/api/v1/payments/verifications/{pver_id}/guide?target_step=CENTER",
        content=jpg_bytes,
        headers={**p_headers, "Content-Type": "image/jpeg"},
    )
    assert res_pay.status_code == 200, res_pay.text
    assert res_pay.json()["face_detected"] is True

    forbidden_pay = client.post(
        f"/api/v1/payments/verifications/{pver_id}/guide?target_step=CENTER",
        content=jpg_bytes,
        headers={"Authorization": f"Bearer {other_token}", "Content-Type": "image/jpeg"},
    )
    assert forbidden_pay.status_code == 403

    with client.websocket_connect(f"/api/v1/payments/verifications/{pver_id}/guide?token={token}") as ws:
        ws.send_bytes(b"STEP:LEFT\n" + jpg_bytes)
        msg = ws.receive_json()
        assert msg["target_step"] == "LEFT"
        assert msg["face_detected"] is True

    # Expired payment verification -> blocked cleanly
    from app.models.payment_verification import PaymentVerification

    with db_session_factory() as db_session:
        pv = db_session.get(PaymentVerification, pver_id)
        assert pv is not None
        pv.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db_session.commit()
    expired_pay = client.post(
        f"/api/v1/payments/verifications/{pver_id}/guide?target_step=CENTER",
        content=jpg_bytes,
        headers={**p_headers, "Content-Type": "image/jpeg"},
    )
    assert expired_pay.status_code == 409
