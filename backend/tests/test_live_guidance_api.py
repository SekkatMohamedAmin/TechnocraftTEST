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

    # WebSocket streaming guidance
    with client.websocket_connect(f"/api/v1/kyc/sessions/{sid}/liveness/guide?token={token}") as ws:
        ws.send_json({"target_step": "CENTER", "image_base64": base64.b64encode(jpg_bytes).decode("ascii")})
        ws_msg = ws.receive_json()
        assert ws_msg["face_detected"] is True
        assert ws_msg["target_step"] == "CENTER"
