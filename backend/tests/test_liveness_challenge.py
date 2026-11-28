"""Tests for DEC-015: server-issued active head-turn challenge, private video upload, and policy gating."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np
import pytest
from sqlalchemy import select

import app.ai.verification_adapter as adapter_module
from ai.liveness.active_challenge import ActiveChallengeResult
from app.ai.verification_adapter import RealAIVerificationAdapter
from app.api.v1.kyc import get_verification_adapter
from app.core.config import Settings
from app.models.audit_event import AuditEvent
from app.models.kyc_session import KYCSession
from app.schemas.kyc import ComponentCheckResult, VerificationOutcomeResponse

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
        biometric_fixtures_enabled=True,
        jwt_secret_key="test-only-ephemeral-signing-key-32bytes!",
        allow_kyc_session_payments=True,  # these suites exercise the legacy DEC-014 path
        biometric_storage_dir=storage_dir,
        liveness_policy="active_challenge",
        max_liveness_video_bytes=2 * 1024 * 1024,
    )


def _static_video_bytes(tmp_path: Path, fixture: str = "person_a_2.jpg", seconds: float = 2.2, fps: int = 10) -> bytes:
    img = cv2.imread(str(_FIXTURES / fixture))
    assert img is not None
    h, w = img.shape[:2]
    scale = 480.0 / max(h, w)
    img = cv2.resize(img, (int(w * scale) // 2 * 2, int(h * scale) // 2 * 2))
    path = tmp_path / f"static_{uuid.uuid4().hex[:6]}.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (img.shape[1], img.shape[0]))
    assert writer.isOpened()
    for _ in range(int(seconds * fps)):
        writer.write(img)
    writer.release()
    return path.read_bytes()


def _session_with_documents(client, headers, front: str = "person_a_1") -> str:
    sid = client.post("/api/v1/kyc/sessions", json={}, headers=headers).json()["session_id"]
    r = client.post(
        f"/api/v1/kyc/sessions/{sid}/documents",
        json={"document_type": "national_id", "front_fixture_ref": front, "back_fixture_ref": front},
        headers=headers,
    )
    assert r.status_code == 200
    return sid


def _upload(client, headers, sid: str, challenge_id: str, body: bytes, content_type: str = "video/x-msvideo"):
    return client.put(
        f"/api/v1/kyc/sessions/{sid}/liveness/video",
        params={"challenge_id": challenge_id},
        content=body,
        headers={**headers, "Content-Type": content_type},
    )


def _stored_files(storage_dir: Path) -> list[Path]:
    """Raw media left on disk. The encrypted staff-evidence store (DEC-026) and dev key files are excluded,
    but every evidence file must be ciphertext (no JPEG / PNG / video header readable on disk)."""
    if not storage_dir.exists():
        return []
    raw: list[Path] = []
    for p in storage_dir.rglob("*"):
        if not p.is_file() or p.name.startswith(".dev_"):
            continue
        if p.relative_to(storage_dir).parts[0] == "evidence":
            head = p.read_bytes()[:16]
            assert not head.startswith((b"\xff\xd8", b"\x89PNG", b"RIFF")) and b"ftyp" not in head, p
            continue
        raw.append(p)
    return raw


def _outcome(status: str, temporal_status: str = "PASS", reason: str = "TEST") -> VerificationOutcomeResponse:
    ok = ComponentCheckResult(status="PASS", measurable=True, score=0.9, detail="test")
    return VerificationOutcomeResponse(
        verification_id=f"ver_{uuid.uuid4().hex[:8]}",
        overall_status=status,  # type: ignore[arg-type]
        face_detection=ok,
        image_quality=ok,
        identity_similarity=ok,
        passive_anti_spoofing=ComponentCheckResult(status="UNAVAILABLE", measurable=False, detail="test"),
        temporal_liveness=ComponentCheckResult(
            status=temporal_status, measurable=True, detail="test", method="ACTIVE_CHALLENGE"  # type: ignore[arg-type]
        ),
        reason=reason,
        executed_at=datetime.now(timezone.utc),
    )


class _ScriptedChallengeAdapter:
    """Test adapter returning a scripted outcome; records that the bound video existed during verification."""

    def __init__(self, status: str) -> None:
        self.status = status
        self.seen_paths: list[Path] = []
        self.seen_sequences: list[list[str]] = []

    def verify_session(self, session_id, document_metadata, capture_metadata):  # pragma: no cover - unused
        raise AssertionError("fixture path must not be used for challenge sessions")

    def verify_active_challenge_session(self, session_id, document_metadata, video_path, expected_sequence, **_kw):
        assert Path(video_path).is_file()
        self.seen_paths.append(Path(video_path))
        self.seen_sequences.append(list(expected_sequence))
        return _outcome(self.status)


def _pay(client, headers, sid: str):
    return client.post(
        "/api/v1/payments/authorize",
        json={
            "amount": "150.00",
            "currency": "DZD",
            "recipient_reference": "merchant_demo_01",
            "verification_session_id": sid,
        },
        headers=headers,
    )


# --- Challenge issuance -------------------------------------------------------------------------


def test_challenge_requires_documents_and_ownership(client, auth_headers_a, auth_headers_b) -> None:
    sid = client.post("/api/v1/kyc/sessions", json={}, headers=auth_headers_a).json()["session_id"]
    r = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "INVALID_STATE_TRANSITION"

    client.post(
        f"/api/v1/kyc/sessions/{sid}/documents",
        json={"document_type": "national_id", "front_fixture_ref": "person_a_1", "back_fixture_ref": "person_a_1"},
        headers=auth_headers_a,
    )
    assert client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_b).status_code == 403
    assert client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge").status_code == 401

    r = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a)
    assert r.status_code == 201
    body = r.json()
    assert body["challenge_id"].startswith("lch_")
    assert len(body["steps"]) == client.app.state.settings.liveness_challenge_length == 5
    assert {"LEFT", "RIGHT"} <= set(body["steps"])
    assert body["attempt"] == 1
    assert body["liveness_method"] == "ACTIVE_CHALLENGE"
    assert "NOT presentation-attack detection" in body["limitations"]


def test_session_response_never_exposes_server_challenge_state(client, auth_headers_a, tmp_path) -> None:
    sid = _session_with_documents(client, auth_headers_a)
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    r = _upload(client, auth_headers_a, sid, ch["challenge_id"], _static_video_bytes(tmp_path))
    assert r.status_code == 200
    body = r.json()
    assert body["state"] == "BIOMETRIC_PENDING"
    assert "liveness_challenge" not in body
    assert "storage_key" not in str(body)
    assert body["capture_metadata"]["capture_mode"] == "active_challenge_video"
    assert body["capture_metadata"]["liveness_verified"] is False


# --- Upload validation ---------------------------------------------------------------------------


def test_upload_rejected_without_or_with_wrong_challenge(client, auth_headers_a, storage_dir, tmp_path) -> None:
    sid = _session_with_documents(client, auth_headers_a)
    video = _static_video_bytes(tmp_path)
    fake_id = f"lch_{uuid.uuid4().hex}"

    r = _upload(client, auth_headers_a, sid, fake_id, video)
    assert r.status_code == 409 and r.json()["error"]["code"] == "LIVENESS_CHALLENGE_NOT_ISSUED"

    client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a)
    r = _upload(client, auth_headers_a, sid, fake_id, video)
    assert r.status_code == 409 and r.json()["error"]["code"] == "LIVENESS_CHALLENGE_MISMATCH"

    r = _upload(client, auth_headers_a, sid, "../../etc/passwd", video)
    assert r.status_code == 422
    assert _stored_files(storage_dir) == []


def test_upload_by_non_owner_stores_nothing(client, auth_headers_a, auth_headers_b, storage_dir, tmp_path) -> None:
    sid = _session_with_documents(client, auth_headers_a)
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    r = _upload(client, auth_headers_b, sid, ch["challenge_id"], _static_video_bytes(tmp_path))
    assert r.status_code == 403
    assert _stored_files(storage_dir) == []


@pytest.mark.parametrize(
    ("content_type", "body", "status", "code"),
    [
        ("application/octet-stream", b"RIFF\x00\x00\x00\x00AVI LIST", 415, "UNSUPPORTED_MEDIA_TYPE"),
        ("video/mp4", b"RIFF\x00\x00\x00\x00AVI LIST", 422, "MEDIA_SIGNATURE_MISMATCH"),
        ("video/x-msvideo", b"<html>not a video</html>", 422, "MEDIA_SIGNATURE_MISMATCH"),
        ("video/x-msvideo", b"", 422, "EMPTY_MEDIA"),
    ],
)
def test_upload_type_and_signature_validation(
    client, auth_headers_a, storage_dir, content_type, body, status, code
) -> None:
    sid = _session_with_documents(client, auth_headers_a)
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    r = _upload(client, auth_headers_a, sid, ch["challenge_id"], body, content_type)
    assert r.status_code == status
    assert r.json()["error"]["code"] == code
    assert _stored_files(storage_dir) == []
    # The challenge is still answerable after a rejected upload.
    assert client.get(f"/api/v1/kyc/sessions/{sid}", headers=auth_headers_a).json()["state"] == "DOCUMENTS_SUBMITTED"


def test_upload_size_cap_enforced(client, auth_headers_a, storage_dir, test_settings) -> None:
    sid = _session_with_documents(client, auth_headers_a)
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    too_big = b"RIFF\x00\x00\x00\x00AVI " + b"\x00" * test_settings.max_liveness_video_bytes
    r = _upload(client, auth_headers_a, sid, ch["challenge_id"], too_big)
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "MEDIA_TOO_LARGE"
    assert _stored_files(storage_dir) == []


def test_expired_challenge_rejected(client, auth_headers_a, db_session_factory, storage_dir, tmp_path) -> None:
    sid = _session_with_documents(client, auth_headers_a)
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    with db_session_factory() as db:
        s = db.get(KYCSession, sid)
        s.liveness_challenge = {
            **s.liveness_challenge,
            "expires_at": (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(),
        }
        db.commit()
    r = _upload(client, auth_headers_a, sid, ch["challenge_id"], _static_video_bytes(tmp_path))
    assert r.status_code == 409 and r.json()["error"]["code"] == "LIVENESS_CHALLENGE_EXPIRED"
    assert _stored_files(storage_dir) == []


def test_challenge_cannot_be_answered_twice(client, auth_headers_a, tmp_path) -> None:
    sid = _session_with_documents(client, auth_headers_a)
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    video = _static_video_bytes(tmp_path)
    assert _upload(client, auth_headers_a, sid, ch["challenge_id"], video).status_code == 200
    r = _upload(client, auth_headers_a, sid, ch["challenge_id"], video)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "INVALID_STATE_TRANSITION"


# --- Verification & policy -----------------------------------------------------------------------


def test_real_models_static_video_fails_challenge_and_blocks_payment(
    client, auth_headers_a, storage_dir, db_session_factory, tmp_path
) -> None:
    sid = _session_with_documents(client, auth_headers_a)
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    assert _upload(client, auth_headers_a, sid, ch["challenge_id"], _static_video_bytes(tmp_path)).status_code == 200
    assert len(_stored_files(storage_dir)) == 1

    r = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a)
    assert r.status_code == 200
    body = r.json()
    vr = body["verification_result"]
    assert body["state"] == "BIOMETRIC_REJECTED"
    assert vr["overall_status"] == "REJECTED"
    assert vr["reason"] == "LIVENESS_CHALLENGE_FAILED"
    assert vr["temporal_liveness"]["status"] == "FAIL"
    assert vr["temporal_liveness"]["method"] == "ACTIVE_CHALLENGE"
    assert vr["passive_anti_spoofing"]["status"] == "NOT_MEASURABLE"  # never reached: challenge failed first
    assert _stored_files(storage_dir) == []  # raw video deleted after verification

    assert _pay(client, auth_headers_a, sid).status_code == 409
    with db_session_factory() as db:
        events = {e.event_type for e in db.scalars(select(AuditEvent).where(AuditEvent.session_id == sid))}
    assert {"LIVENESS_CHALLENGE_ISSUED", "LIVENESS_VIDEO_RECEIVED", "BIOMETRIC_VERIFICATION_RUN"} <= events


def test_active_challenge_policy_allows_payment_without_pad(client, auth_headers_a, storage_dir, tmp_path) -> None:
    adapter = _ScriptedChallengeAdapter("APPROVED")
    client.app.dependency_overrides[get_verification_adapter] = lambda: adapter
    sid = _session_with_documents(client, auth_headers_a)
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    _upload(client, auth_headers_a, sid, ch["challenge_id"], _static_video_bytes(tmp_path))

    r = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a)
    assert r.json()["state"] == "BIOMETRIC_APPROVED"
    assert adapter.seen_sequences == [ch["steps"]]
    assert not adapter.seen_paths[0].exists()
    assert _stored_files(storage_dir) == []

    pay = _pay(client, auth_headers_a, sid)
    assert pay.status_code == 200, pay.text
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "9850.00"
    assert _pay(client, auth_headers_a, sid).status_code == 409  # one-time consumption still enforced


def test_strict_pad_policy_blocks_payment_even_for_approved_challenge(
    client, auth_headers_a, test_settings, tmp_path
) -> None:
    adapter = _ScriptedChallengeAdapter("APPROVED")
    client.app.dependency_overrides[get_verification_adapter] = lambda: adapter
    sid = _session_with_documents(client, auth_headers_a)
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    _upload(client, auth_headers_a, sid, ch["challenge_id"], _static_video_bytes(tmp_path))
    assert client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a).json()["state"] == (
        "BIOMETRIC_APPROVED"
    )

    test_settings.liveness_policy = "strict_pad"
    r = _pay(client, auth_headers_a, sid)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "BIOMETRIC_VERIFICATION_INSUFFICIENT"
    assert client.get("/api/v1/wallet", headers=auth_headers_a).json()["balance"] == "10000.00"


def test_insufficient_evidence_allows_retry_until_attempts_exhausted(
    client, auth_headers_a, test_settings, tmp_path
) -> None:
    client.app.dependency_overrides[get_verification_adapter] = lambda: _ScriptedChallengeAdapter("INSUFFICIENT_EVIDENCE")
    sid = _session_with_documents(client, auth_headers_a)
    video = _static_video_bytes(tmp_path)
    for attempt in range(1, test_settings.liveness_max_attempts + 1):
        ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
        assert ch["attempt"] == attempt
        _upload(client, auth_headers_a, sid, ch["challenge_id"], video)
        state = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a).json()["state"]
        expected = "DOCUMENTS_SUBMITTED" if attempt < test_settings.liveness_max_attempts else "MANUAL_REVIEW"
        assert state == expected


# --- Adapter decision logic with real YuNet/SFace matching ---------------------------------------


def _patched_challenge(monkeypatch, status: str, reference_fixture: str | None) -> None:
    """Replace the head-turn evaluator inside the staged pipeline (no real head-turn video exists, KI-12).

    On PASS the stub hands back the fixture as the frontal 'live selfie' frame (real YuNet/SFace run on it).
    """
    import ai.pipeline.biometric_pipeline as bp
    from ai.liveness.active_challenge import CenterFrame

    def fake_eval(video_path, expected_sequence, detector, recognizer, quality_assessor=None, **_kw):
        centers = []
        if status == "PASS" and reference_fixture:
            ref = cv2.imread(str(_FIXTURES / reference_fixture))
            face = detector.detect(ref, target_size=(640, 640)).selected_face
            emb = recognizer.extract_embedding(ref, face.raw_row).embedding
            centers = [CenterFrame(ref, face, emb, "ACCEPTABLE")]
        return ActiveChallengeResult(
            status=status,  # type: ignore[arg-type]
            reason_codes=["ACTIVE_CHALLENGE_COMPLETED" if status == "PASS" else "CHALLENGE_INCOMPLETE"],
            expected_sequence=list(expected_sequence),
            observed_sequence=["CENTER", *expected_sequence],
            sampled_frames=20,
            usable_frames=20,
            min_identity_consistency=0.9,
            reference_frame=centers[0].image if centers else None,
            latency_ms=1.0,
            center_frames=centers,
        )

    monkeypatch.setattr(bp, "evaluate_active_challenge", fake_eval)


@pytest.mark.parametrize(
    ("policy", "selfie", "expected_status", "expected_reason"),
    [
        ("active_challenge", "person_a_2.jpg", "APPROVED", "APPROVED_ACTIVE_CHALLENGE_POLICY"),
        ("active_challenge", "person_b_1.jpg", "REJECTED", "IDENTITY_MISMATCH"),
        ("strict_pad", "person_a_2.jpg", "EVIDENCE_COLLECTED", "EVIDENCE_COLLECTED_AUTO_DECISION_DISABLED"),
    ],
)
def test_adapter_decision_uses_policy_and_vendor_threshold(
    monkeypatch, tmp_path, policy, selfie, expected_status, expected_reason
) -> None:
    cfg = Settings(biometric_fixtures_enabled=True, liveness_policy=policy)
    _patched_challenge(monkeypatch, "PASS", selfie)
    adapter = RealAIVerificationAdapter(cfg=cfg)
    out = adapter.verify_active_challenge_session(
        session_id="s", document_metadata={"front_fixture_ref": "person_a_1"},
        video_path=tmp_path / "unused.avi", expected_sequence=["LEFT", "CENTER", "RIGHT", "CENTER"],
    )
    assert out.overall_status == expected_status, out.model_dump()
    assert out.reason == expected_reason
    # DEC-018/019: the passive PAD ensemble now runs on the live frame (real MiniFASNet weights).
    assert out.passive_anti_spoofing.status == "PASS"
    assert out.passive_anti_spoofing.method == "MINIFASNET_V2_V1SE"
    assert out.temporal_liveness.method == "ACTIVE_CHALLENGE"
    assert "NOT presentation-attack detection" in out.temporal_liveness.detail
    assert "uncalibrated" in out.identity_similarity.detail
    # Scores never reach the client model; the full spec JSON is kept server-side.
    assert all(c.score is None for c in (out.face_detection, out.image_quality, out.identity_similarity,
                                         out.passive_anti_spoofing, out.temporal_liveness))
    spec = out.pipeline_result
    assert {"decision", "face_similarity", "liveness_score", "quality_score", "reason", "stages"} <= set(spec)
    assert "pipeline_result" not in out.model_dump()


def test_adapter_fixtures_disabled_fails_closed(tmp_path) -> None:
    adapter = RealAIVerificationAdapter(cfg=Settings(biometric_fixtures_enabled=False, liveness_policy="active_challenge"))
    out = adapter.verify_active_challenge_session(
        session_id="s", document_metadata={"front_fixture_ref": "person_a_1"},
        video_path=tmp_path / "unused.avi", expected_sequence=["LEFT", "RIGHT", "CENTER"],
    )
    assert out.overall_status == "PROCESSING_ERROR"
    assert out.reason == "BIOMETRIC_FIXTURES_DISABLED"


# --- Review fixes (H1 concurrent verify, L2 oracle, M3 environment guard) -------------------------


def test_concurrent_verify_processes_evidence_once(client, auth_headers_a, tmp_path) -> None:
    import threading
    from concurrent.futures import ThreadPoolExecutor

    gate = threading.Event()

    class _SlowAdapter(_ScriptedChallengeAdapter):
        def verify_active_challenge_session(self, **kwargs):
            gate.wait(timeout=5)
            return super().verify_active_challenge_session(**kwargs)

    adapter = _SlowAdapter("REJECTED")
    client.app.dependency_overrides[get_verification_adapter] = lambda: adapter
    sid = _session_with_documents(client, auth_headers_a)
    ch = client.post(f"/api/v1/kyc/sessions/{sid}/liveness/challenge", headers=auth_headers_a).json()
    _upload(client, auth_headers_a, sid, ch["challenge_id"], _static_video_bytes(tmp_path))

    def verify():
        return client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=auth_headers_a)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(verify) for _ in range(2)]
        # Give both requests time to reach the claim, then release the first one.
        threading.Timer(0.5, gate.set).start()
        codes = sorted(f.result().status_code for f in futures)
    assert codes == [200, 409]
    assert len(adapter.seen_paths) == 1
    assert client.get(f"/api/v1/kyc/sessions/{sid}", headers=auth_headers_a).json()["state"] == "BIOMETRIC_REJECTED"


def test_challenge_detail_does_not_leak_observed_sequence(monkeypatch, tmp_path) -> None:
    cfg = Settings(biometric_fixtures_enabled=True, liveness_policy="active_challenge")
    _patched_challenge(monkeypatch, "PASS", "person_a_2.jpg")
    out = RealAIVerificationAdapter(cfg=cfg).verify_active_challenge_session(
        session_id="s", document_metadata={"front_fixture_ref": "person_a_1"},
        video_path=tmp_path / "unused.avi", expected_sequence=["LEFT", "CENTER", "RIGHT", "CENTER", "LEFT"],
    )
    for token in ("LEFT", "RIGHT", "->"):
        assert token not in out.temporal_liveness.detail


@pytest.mark.parametrize("env", ["production", "staging", "Production"])
def test_active_challenge_policy_refused_outside_dev_or_demo(env) -> None:
    with pytest.raises(ValueError, match="only permitted"):
        Settings(app_env=env, liveness_policy="active_challenge")
    assert Settings(app_env=env, liveness_policy="strict_pad").liveness_policy == "strict_pad"
    assert Settings(app_env="demo", liveness_policy="active_challenge").liveness_policy == "active_challenge"


# --- Phase-1 review regressions (DEC-019): adapter mapping -----------------------------------------


def _adapter_with_pad_score(cfg: Settings, monkeypatch, score: float) -> RealAIVerificationAdapter:
    from ai.liveness.passive_pad import PadResult

    adapter = RealAIVerificationAdapter(cfg=cfg)
    adapter._ensure_models_loaded()
    models = adapter._biometric_models()
    assert models.pad is not None
    monkeypatch.setattr(models.pad, "score_frames", lambda frames: PadResult("OK", score, [score], "stub", 0.0))
    return adapter


@pytest.mark.parametrize(
    ("policy", "status", "reason"),
    [
        ("active_challenge", "REJECTED", "PASSIVE_LIVENESS_FAILED"),
        # M4: under strict_pad the uncalibrated passive score never auto-rejects.
        ("strict_pad", "EVIDENCE_COLLECTED", "EVIDENCE_COLLECTED_AUTO_DECISION_DISABLED"),
    ],
)
def test_low_passive_score_mapping_and_no_match_oracle(monkeypatch, tmp_path, policy, status, reason) -> None:
    _patched_challenge(monkeypatch, "PASS", "person_a_2.jpg")
    adapter = _adapter_with_pad_score(Settings(biometric_fixtures_enabled=True, liveness_policy=policy), monkeypatch, 0.05)
    out = adapter.verify_active_challenge_session(
        session_id="s", document_metadata={"front_fixture_ref": "person_a_1"},
        video_path=tmp_path / "unused.avi", expected_sequence=["LEFT", "CENTER", "RIGHT", "CENTER", "LEFT"],
    )
    assert (out.overall_status, out.reason) == (status, reason)
    assert out.passive_anti_spoofing.status == "FAIL"
    # H2: identity is never measured for a frame judged not live.
    assert out.identity_similarity.status == "NOT_MEASURABLE"
    assert out.enrollment_embedding is None


def test_quality_warning_routes_to_manual_review(monkeypatch, tmp_path) -> None:
    """M1: a quality WARNING never auto-approves onboarding."""
    import ai.pipeline.biometric_pipeline as bp

    _patched_challenge(monkeypatch, "PASS", "person_a_2.jpg")
    real = bp.quality_score
    monkeypatch.setattr(bp, "quality_score", lambda result: min(real(result), 0.6))
    adapter = RealAIVerificationAdapter(cfg=Settings(biometric_fixtures_enabled=True, liveness_policy="active_challenge"))
    out = adapter.verify_active_challenge_session(
        session_id="s", document_metadata={"front_fixture_ref": "person_a_1"},
        video_path=tmp_path / "unused.avi", expected_sequence=["LEFT", "CENTER", "RIGHT", "CENTER", "LEFT"],
    )
    assert (out.overall_status, out.reason) == ("EVIDENCE_COLLECTED", "QUALITY_REVIEW_REQUIRED")
    assert out.image_quality.status == "WARNING"
