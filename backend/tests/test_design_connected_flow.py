"""Tests for DEC-017: ID document upload, biometric enrollment, payment step-up, and history.

Matching uses the real YuNet + SFace models. The head-turn evaluator is patched (no real
head-turn recording exists yet, KI-12) so the reference frame is a controlled fixture image.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.models.audit_event import AuditEvent
from app.models.biometric_template import BiometricTemplate
from app.models.kyc_session import KYCSession
from app.models.payment_verification import PaymentVerification
from tests.test_liveness_challenge import _patched_challenge, _static_video_bytes, _stored_files, _upload

_REPO_ROOT = Path(__file__).resolve().parents[2]
_FIXTURES = _REPO_ROOT / "data" / "synthetic"


@pytest.fixture()
def storage_dir(tmp_path: Path) -> Path:
    return tmp_path / "private_media"


@pytest.fixture()
def test_settings(storage_dir: Path) -> Settings:  # overrides conftest fixture for this module
    return Settings(
        app_env="development",
        dev_auth_enabled=True,
        biometric_fixtures_enabled=False,  # uploaded documents must work without fixtures
        jwt_secret_key="test-only-ephemeral-signing-key-32bytes!",
        biometric_storage_dir=storage_dir,
        liveness_policy="active_challenge",
    )


def _jpeg(name: str = "person_a_1.jpg") -> bytes:
    return (_FIXTURES / name).read_bytes()


def _put_doc(client, headers, sid: str, side: str, body: bytes, document_type: str = "national_id", ct: str = "image/jpeg"):
    return client.put(
        f"/api/v1/kyc/sessions/{sid}/documents/{side}",
        params={"document_type": document_type},
        content=body,
        headers={**headers, "Content-Type": ct},
    )


def _new_session(client, headers) -> str:
    return client.post("/api/v1/kyc/sessions", json={}, headers=headers).json()["session_id"]


def _enroll(client, headers, monkeypatch, tmp_path, doc: str = "person_a_1.jpg", selfie: str = "person_a_2.jpg") -> str:
    """Open an account end to end with uploaded documents; returns the session id."""
    sid = _new_session(client, headers)
    assert _put_doc(client, headers, sid, "front", _jpeg(doc)).status_code == 200
    r = _put_doc(client, headers, sid, "back", _jpeg(doc))
    assert r.json()["state"] == "DOCUMENTS_SUBMITTED"
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=headers).json()
    assert _upload(client, headers, sid, ch["challenge_id"], _static_video_bytes(tmp_path)).status_code == 200
    _patched_challenge(monkeypatch, "PASS", selfie)
    v = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=headers).json()
    assert v["state"] == "BIOMETRIC_APPROVED", v["verification_result"]
    sub = client.post(f"/api/v1/kyc/sessions/{sid}/submit", json={"personal_information": {"city": "Alger"}}, headers=headers)
    assert sub.status_code == 200 and sub.json()["biometric_enrolled"] is True
    return sid


def _intent(amount: str = "2500.00", recipient: str = "EL-AMIR") -> dict:
    return {"amount": amount, "currency": "DZD", "recipient_reference": recipient}


def _step_up(client, headers, tmp_path, intent: dict | None = None):
    ch = client.post("/api/v1/payments/verifications", json=intent or _intent(), headers=headers)
    assert ch.status_code == 201, ch.text
    body = ch.json()
    res = client.put(
        f"/api/v1/payments/verifications/{body['verification_id']}/video",
        content=_static_video_bytes(tmp_path),
        headers={**headers, "Content-Type": "video/x-msvideo"},
    )
    return body, res


# --- 8.1 Document upload -------------------------------------------------------------------------


def test_document_upload_moves_to_documents_submitted_without_leaking_paths(client, auth_headers_a, storage_dir) -> None:
    sid = _new_session(client, auth_headers_a)
    r = _put_doc(client, auth_headers_a, sid, "front", _jpeg())
    assert r.status_code == 200 and r.json()["state"] == "CREATED"
    r = _put_doc(client, auth_headers_a, sid, "back", _jpeg())
    body = r.json()
    assert body["state"] == "DOCUMENTS_SUBMITTED"
    assert body["document_metadata"]["source"] == "upload"
    assert body["document_metadata"]["sides_received"] == ["back", "front"]
    assert "document_media" not in body and "storage" not in str(body)
    assert len(_stored_files(storage_dir)) == 2


def test_passport_needs_front_only_and_rejects_back(client, auth_headers_a) -> None:
    sid = _new_session(client, auth_headers_a)
    r = _put_doc(client, auth_headers_a, sid, "back", _jpeg(), document_type="passport")
    assert r.status_code == 422 and r.json()["error"]["code"] == "DOCUMENT_SIDE_NOT_ALLOWED"
    r = _put_doc(client, auth_headers_a, sid, "front", _jpeg(), document_type="passport")
    assert r.json()["state"] == "DOCUMENTS_SUBMITTED"


def test_document_type_mismatch_between_sides(client, auth_headers_a) -> None:
    sid = _new_session(client, auth_headers_a)
    _put_doc(client, auth_headers_a, sid, "front", _jpeg())
    r = _put_doc(client, auth_headers_a, sid, "front", _jpeg(), document_type="passport")
    assert r.status_code == 409 and r.json()["error"]["code"] == "DOCUMENT_TYPE_MISMATCH"


def test_reuploading_a_side_replaces_and_deletes_old_file(client, auth_headers_a, storage_dir) -> None:
    sid = _new_session(client, auth_headers_a)
    _put_doc(client, auth_headers_a, sid, "front", _jpeg())
    first = set(_stored_files(storage_dir))
    _put_doc(client, auth_headers_a, sid, "front", _jpeg("person_a_2.jpg"))
    second = set(_stored_files(storage_dir))
    assert len(second) == 1 and first.isdisjoint(second)


@pytest.mark.parametrize(
    ("body", "ct", "status", "code"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "image/jpeg", 422, "MEDIA_SIGNATURE_MISMATCH"),
        (b"GIF89a....", "image/gif", 415, "UNSUPPORTED_MEDIA_TYPE"),
        (b"", "image/jpeg", 422, "EMPTY_MEDIA"),
        (b"\xff\xd8\xff\xe0" + b"\x00" * 32, "image/jpeg", 422, "INVALID_IMAGE"),
    ],
)
def test_document_upload_validation(client, auth_headers_a, storage_dir, body, ct, status, code) -> None:
    sid = _new_session(client, auth_headers_a)
    r = _put_doc(client, auth_headers_a, sid, "front", body, ct=ct)
    assert r.status_code == status and r.json()["error"]["code"] == code
    assert _stored_files(storage_dir) == []


def test_tiny_image_rejected(client, auth_headers_a, tmp_path, storage_dir) -> None:
    import cv2
    import numpy as np

    ok, buf = cv2.imencode(".png", np.zeros((50, 50, 3), dtype=np.uint8))
    assert ok
    sid = _new_session(client, auth_headers_a)
    r = _put_doc(client, auth_headers_a, sid, "front", buf.tobytes(), ct="image/png")
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_IMAGE"
    assert _stored_files(storage_dir) == []


def test_document_upload_by_non_owner_stores_nothing(client, auth_headers_a, auth_headers_b, storage_dir) -> None:
    sid = _new_session(client, auth_headers_a)
    r = _put_doc(client, auth_headers_b, sid, "front", _jpeg())
    assert r.status_code == 403
    assert _stored_files(storage_dir) == []


def test_document_upload_only_in_created(client, auth_headers_a) -> None:
    sid = _new_session(client, auth_headers_a)
    _put_doc(client, auth_headers_a, sid, "front", _jpeg())
    _put_doc(client, auth_headers_a, sid, "back", _jpeg())
    r = _put_doc(client, auth_headers_a, sid, "front", _jpeg())
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_STATE_TRANSITION"


# --- 8.1/8.2 Verification with uploaded document + enrollment --------------------------------------


def test_uploaded_document_flow_enrolls_and_purges_media(
    client, auth_headers_a, monkeypatch, tmp_path, storage_dir, db_session_factory
) -> None:
    assert client.get("/api/v1/biometric/enrollment", headers=auth_headers_a).json() == {
        "enrolled": False, "enrolled_at": None, "model": None,
    }
    sid = _enroll(client, auth_headers_a, monkeypatch, tmp_path)
    assert _stored_files(storage_dir) == []  # documents and video deleted after the decision

    status = client.get("/api/v1/biometric/enrollment", headers=auth_headers_a).json()
    assert status["enrolled"] is True and status["model"] == "sface_2021dec"
    assert client.get("/api/v1/biometric/enrollment", headers=auth_headers_a).json()["enrolled"] is True

    with db_session_factory() as db:
        session = db.get(KYCSession, sid)
        assert session.enrollment_embedding is None  # moved into the template
        templates = db.scalars(select(BiometricTemplate)).all()
        assert len(templates) == 1 and len(templates[0].embedding) == 128 * 4
        events = {e.event_type for e in db.scalars(select(AuditEvent))}
    assert "BIOMETRIC_TEMPLATE_ENROLLED" in events
    # The template never leaks through the session API.
    assert "embedding" not in client.get(f"/api/v1/kyc/sessions/{sid}", headers=auth_headers_a).text


def test_re_enrollment_replaces_active_template(client, auth_headers_a, monkeypatch, tmp_path, db_session_factory) -> None:
    _enroll(client, auth_headers_a, monkeypatch, tmp_path)
    _enroll(client, auth_headers_a, monkeypatch, tmp_path)
    with db_session_factory() as db:
        rows = db.scalars(select(BiometricTemplate)).all()
    assert len(rows) == 2 and sum(1 for r in rows if r.active) == 1


def test_uploaded_document_of_other_person_is_rejected(client, auth_headers_a, monkeypatch, tmp_path) -> None:
    sid = _new_session(client, auth_headers_a)
    _put_doc(client, auth_headers_a, sid, "front", _jpeg("person_b_1.jpg"))
    _put_doc(client, auth_headers_a, sid, "back", _jpeg("person_b_1.jpg"))
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    _upload(client, auth_headers_a, sid, ch["challenge_id"], _static_video_bytes(tmp_path))
    _patched_challenge(monkeypatch, "PASS", "person_a_2.jpg")
    v = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a).json()
    assert v["state"] == "BIOMETRIC_REJECTED"
    assert v["verification_result"]["reason"] == "IDENTITY_MISMATCH"
    assert client.get("/api/v1/biometric/enrollment", headers=auth_headers_a).json()["enrolled"] is False


# --- 8.3-8.5 Payment step-up -----------------------------------------------------------------------


def test_step_up_requires_enrollment(client, auth_headers_a) -> None:
    r = client.post("/api/v1/payments/verifications", json=_intent(), headers=auth_headers_a)
    assert r.status_code == 409 and r.json()["error"]["code"] == "BIOMETRIC_NOT_ENROLLED"


def test_step_up_approved_authorizes_exact_intent_once(client, auth_headers_a, monkeypatch, tmp_path, storage_dir) -> None:
    _enroll(client, auth_headers_a, monkeypatch, tmp_path)
    _patched_challenge(monkeypatch, "PASS", "person_a_1.jpg")
    ch, res = _step_up(client, auth_headers_a, tmp_path)
    assert ch["verification_id"].startswith("pver_") and len(ch["steps"]) == 5
    body = res.json()
    assert res.status_code == 200 and body["status"] == "APPROVED", body
    assert body["identity_match"]["status"] == "PASS" and body["identity_match"]["score"] is None
    assert body["passive_anti_spoofing"]["status"] == "PASS"
    assert body["passive_anti_spoofing"]["score"] is None
    assert body["valid_until"] is not None
    assert _stored_files(storage_dir) == []

    pay = client.post(
        "/api/v1/payments/authorize",
        json={**_intent(), "verification_session_id": ch["verification_id"]},
        headers=auth_headers_a,
    )
    assert pay.status_code == 200, pay.text
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "7500.00"

    replay = client.post(
        "/api/v1/payments/authorize",
        json={**_intent(), "verification_session_id": ch["verification_id"]},
        headers=auth_headers_a,
    )
    assert replay.status_code == 409 and replay.json()["error"]["code"] == "VERIFICATION_SESSION_ALREADY_CONSUMED"

    history = client.get("/api/v1/payments", headers=auth_headers_a).json()["items"]
    assert [i["status"] for i in history] == ["REJECTED", "AUTHORIZED"]
    assert history[1]["payment_id"] == pay.json()["payment_id"]


@pytest.mark.parametrize(
    "changed",
    [
        {"amount": "2500.01"},
        {"recipient_reference": "OTHER-MERCHANT"},
    ],
)
def test_step_up_bound_to_amount_and_recipient(client, auth_headers_a, monkeypatch, tmp_path, changed) -> None:
    _enroll(client, auth_headers_a, monkeypatch, tmp_path)
    _patched_challenge(monkeypatch, "PASS", "person_a_1.jpg")
    ch, res = _step_up(client, auth_headers_a, tmp_path)
    assert res.json()["status"] == "APPROVED"
    pay = client.post(
        "/api/v1/payments/authorize",
        json={**_intent(), **changed, "verification_session_id": ch["verification_id"]},
        headers=auth_headers_a,
    )
    assert pay.status_code == 409 and pay.json()["error"]["code"] == "VERIFICATION_PAYMENT_MISMATCH"
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "10000.00"


@pytest.mark.parametrize(
    ("status", "reference", "expected", "reason"),
    [
        ("PASS", "person_b_1.jpg", "REJECTED", "IDENTITY_MISMATCH"),
        ("FAIL", None, "REJECTED", "LIVENESS_CHALLENGE_FAILED"),
        ("INSUFFICIENT_EVIDENCE", None, "RETRY", "LIVENESS_EVIDENCE_INSUFFICIENT"),
    ],
)
def test_step_up_failures_never_authorize(
    client, auth_headers_a, monkeypatch, tmp_path, status, reference, expected, reason
) -> None:
    _enroll(client, auth_headers_a, monkeypatch, tmp_path)
    _patched_challenge(monkeypatch, status, reference)
    ch, res = _step_up(client, auth_headers_a, tmp_path)
    assert res.json()["status"] == expected and res.json()["reason"] == reason
    pay = client.post(
        "/api/v1/payments/authorize",
        json={**_intent(), "verification_session_id": ch["verification_id"]},
        headers=auth_headers_a,
    )
    assert pay.status_code == 409 and pay.json()["error"]["code"] == "VERIFICATION_NOT_APPROVED"


def test_step_up_video_once_and_owner_only(client, auth_headers_a, auth_headers_b, monkeypatch, tmp_path, storage_dir) -> None:
    _enroll(client, auth_headers_a, monkeypatch, tmp_path)
    _patched_challenge(monkeypatch, "PASS", "person_a_1.jpg")
    ch = client.post("/api/v1/payments/verifications", json=_intent(), headers=auth_headers_a).json()
    url = f"/api/v1/payments/verifications/{ch['verification_id']}/video"
    video = _static_video_bytes(tmp_path)
    other = client.put(url, content=video, headers={**auth_headers_b, "Content-Type": "video/x-msvideo"})
    assert other.status_code == 403 and _stored_files(storage_dir) == []
    assert client.put(url, content=video, headers={**auth_headers_a, "Content-Type": "video/x-msvideo"}).status_code == 200
    again = client.put(url, content=video, headers={**auth_headers_a, "Content-Type": "video/x-msvideo"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "VERIFICATION_ALREADY_USED"
    stolen = client.post(
        "/api/v1/payments/authorize",
        json={**_intent(), "verification_session_id": ch["verification_id"]},
        headers=auth_headers_b,
    )
    assert stolen.status_code == 403


def test_step_up_expired_challenge_and_stale_approval(
    client, auth_headers_a, monkeypatch, tmp_path, db_session_factory
) -> None:
    _enroll(client, auth_headers_a, monkeypatch, tmp_path)
    _patched_challenge(monkeypatch, "PASS", "person_a_1.jpg")
    ch = client.post("/api/v1/payments/verifications", json=_intent(), headers=auth_headers_a).json()
    with db_session_factory() as db:
        db.get(PaymentVerification, ch["verification_id"]).expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    r = client.put(
        f"/api/v1/payments/verifications/{ch['verification_id']}/video",
        content=_static_video_bytes(tmp_path),
        headers={**auth_headers_a, "Content-Type": "video/x-msvideo"},
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "VERIFICATION_EXPIRED"

    ch2, res = _step_up(client, auth_headers_a, tmp_path)
    assert res.json()["status"] == "APPROVED"
    with db_session_factory() as db:
        db.get(PaymentVerification, ch2["verification_id"]).executed_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
    pay = client.post(
        "/api/v1/payments/authorize",
        json={**_intent(), "verification_session_id": ch2["verification_id"]},
        headers=auth_headers_a,
    )
    assert pay.status_code == 409 and pay.json()["error"]["code"] == "VERIFICATION_EXPIRED_STALE"


def test_strict_pad_policy_never_approves_step_up(client, auth_headers_a, monkeypatch, tmp_path, test_settings) -> None:
    _enroll(client, auth_headers_a, monkeypatch, tmp_path)
    test_settings.liveness_policy = "strict_pad"
    _patched_challenge(monkeypatch, "PASS", "person_a_1.jpg")
    _, res = _step_up(client, auth_headers_a, tmp_path)
    assert res.json()["status"] == "REJECTED" and res.json()["reason"] == "PAD_REQUIRED"


def test_payment_history_is_owner_only(client, auth_headers_a, auth_headers_b) -> None:
    client.post(
        "/api/v1/payments/authorize",
        json={**_intent(), "verification_session_id": "kyc_sess_missing"},
        headers=auth_headers_a,
    )
    assert len(client.get("/api/v1/payments", headers=auth_headers_a).json()["items"]) == 1
    assert client.get("/api/v1/payments", headers=auth_headers_b).json()["items"] == []
    assert client.get("/api/v1/payments").status_code == 401
    assert client.get("/api/v1/payments", params={"limit": 0}, headers=auth_headers_a).status_code == 422


# --- Security review regressions (DEC-017 review) ---------------------------------------------------


def test_legacy_kyc_session_cannot_pay_without_step_up(client, auth_headers_a, monkeypatch, tmp_path) -> None:
    """H1: an approved-but-unsubmitted KYC session must not authorise a payment directly."""
    sid = _new_session(client, auth_headers_a)
    _put_doc(client, auth_headers_a, sid, "front", _jpeg())
    _put_doc(client, auth_headers_a, sid, "back", _jpeg())
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    _upload(client, auth_headers_a, sid, ch["challenge_id"], _static_video_bytes(tmp_path))
    _patched_challenge(monkeypatch, "PASS", "person_a_2.jpg")
    assert client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a).json()["state"] == "BIOMETRIC_APPROVED"
    pay = client.post(
        "/api/v1/payments/authorize",
        json={**_intent("9999.00", "ANYONE"), "verification_session_id": sid},
        headers=auth_headers_a,
    )
    assert pay.status_code == 409 and pay.json()["error"]["code"] == "STEP_UP_REQUIRED"
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "10000.00"


def test_expiry_via_get_purges_documents_and_embedding(
    client, auth_headers_a, storage_dir, db_session_factory
) -> None:
    """M1/L3: lazy expiry through GET must delete files in the app's own storage dir."""
    sid = _new_session(client, auth_headers_a)
    _put_doc(client, auth_headers_a, sid, "front", _jpeg())
    assert len(_stored_files(storage_dir)) == 1
    with db_session_factory() as db:
        s = db.get(KYCSession, sid)
        s.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        s.enrollment_embedding = b"x" * 512
        db.commit()
    assert client.get(f"/api/v1/kyc/sessions/{sid}", headers=auth_headers_a).json()["state"] == "EXPIRED"
    assert _stored_files(storage_dir) == []
    with db_session_factory() as db:
        assert db.get(KYCSession, sid).enrollment_embedding is None


def test_attempts_exhausted_purges_documents(client, auth_headers_a, storage_dir, test_settings) -> None:
    """M2: moving to MANUAL_REVIEW must delete the uploaded ID images."""
    from app.api.v1.kyc import get_verification_adapter
    from tests.test_liveness_challenge import _ScriptedChallengeAdapter

    client.app.dependency_overrides[get_verification_adapter] = lambda: _ScriptedChallengeAdapter("INSUFFICIENT_EVIDENCE")
    sid = _new_session(client, auth_headers_a)
    _put_doc(client, auth_headers_a, sid, "front", _jpeg())
    _put_doc(client, auth_headers_a, sid, "back", _jpeg())
    for _ in range(test_settings.liveness_max_attempts):
        ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
        _upload(client, auth_headers_a, sid, ch["challenge_id"], b"RIFF\x00\x00\x00\x00AVI LIST")
        client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a)
    assert client.get(f"/api/v1/kyc/sessions/{sid}", headers=auth_headers_a).json()["state"] == "MANUAL_REVIEW"
    assert _stored_files(storage_dir) == []


def test_png_decompression_bomb_rejected(client, auth_headers_a, storage_dir) -> None:
    """M3: a small file whose header declares > 16 MP must be refused before decoding."""
    import struct
    import zlib

    width = height = 5000
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)  # noqa: E731
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")
    sid = _new_session(client, auth_headers_a)
    r = _put_doc(client, auth_headers_a, sid, "front", png, ct="image/png")
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_IMAGE"
    assert _stored_files(storage_dir) == []


def test_approved_step_up_unusable_after_switch_to_strict_pad(
    client, auth_headers_a, monkeypatch, tmp_path, test_settings
) -> None:
    """L2: the liveness policy is re-checked at authorisation time."""
    _enroll(client, auth_headers_a, monkeypatch, tmp_path)
    _patched_challenge(monkeypatch, "PASS", "person_a_1.jpg")
    ch, res = _step_up(client, auth_headers_a, tmp_path)
    assert res.json()["status"] == "APPROVED"
    test_settings.liveness_policy = "strict_pad"
    pay = client.post(
        "/api/v1/payments/authorize",
        json={**_intent(), "verification_session_id": ch["verification_id"]},
        headers=auth_headers_a,
    )
    assert pay.status_code == 409 and pay.json()["error"]["code"] == "BIOMETRIC_VERIFICATION_INSUFFICIENT"


def test_amount_upper_bound(client, auth_headers_a) -> None:
    r = client.post("/api/v1/payments/verifications", json=_intent("1000000000.01"), headers=auth_headers_a)
    assert r.status_code == 422
