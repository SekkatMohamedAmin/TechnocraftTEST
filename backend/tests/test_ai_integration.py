"""Integration tests for Milestone 3B/3C: RealAIVerificationAdapter via FastAPI."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from app.ai.fixture_registry import FixtureRegistry
from app.ai.verification_adapter import RealAIVerificationAdapter
from app.api.v1.kyc import get_verification_adapter


def _run_verify_flow(client, headers: dict[str, str], front_ref: str, selfie_ref: str) -> dict:
    sid = client.post("/api/v1/kyc/sessions", json={}, headers=headers).json()["session_id"]
    r_doc = client.post(
        f"/api/v1/kyc/sessions/{sid}/documents",
        json={
            "document_type": "national_id",
            "front_fixture_ref": front_ref,
            "back_fixture_ref": front_ref,
        },
        headers=headers,
    )
    assert r_doc.status_code == 200
    r_cap = client.post(
        f"/api/v1/kyc/sessions/{sid}/captures",
        json={
            "selfie_with_id_ref": selfie_ref,
            "live_video_ref": "synthetic_video_placeholder",
            "video_duration_seconds": 3.5,
        },
        headers=headers,
    )
    assert r_cap.status_code == 200
    r_ver = client.post(f"/api/v1/kyc/sessions/{sid}/biometric/verify", headers=headers)
    assert r_ver.status_code == 200
    return r_ver.json()


def _server_score(db_session_factory, session_id: str) -> float:
    """Scores are admin-only (DEC-019): read them from the server-side record, not the API."""
    from app.models.kyc_session import KYCSession

    with db_session_factory() as db:
        record = db.get(KYCSession, session_id).pipeline_result
    return record["legacy_outcome"]["identity_similarity"]["score"]


def test_real_ai_same_person_and_different_person_no_auto_approval(client, auth_headers_a, db_session_factory) -> None:
    same = _run_verify_flow(client, auth_headers_a, "person_a_1", "person_a_2")
    assert same["state"] == "MANUAL_REVIEW"
    vr_same = same["verification_result"]
    assert vr_same["overall_status"] == "EVIDENCE_COLLECTED"
    assert vr_same["face_detection"]["status"] == "PASS"
    assert vr_same["identity_similarity"]["status"] == "PASS"
    assert vr_same["identity_similarity"]["score"] is None  # not exposed to clients
    assert vr_same["passive_anti_spoofing"]["status"] == "UNAVAILABLE"
    assert vr_same["temporal_liveness"]["status"] == "NOT_IMPLEMENTED"
    same_score = _server_score(db_session_factory, same["session_id"])
    assert same_score > 0.5

    self_match = _run_verify_flow(client, auth_headers_a, "person_a_1", "person_a_1")
    assert self_match["state"] == "MANUAL_REVIEW"
    assert _server_score(db_session_factory, self_match["session_id"]) > 0.99

    diff = _run_verify_flow(client, auth_headers_a, "person_a_1", "person_b_1")
    assert diff["state"] == "MANUAL_REVIEW"
    assert diff["verification_result"]["overall_status"] == "EVIDENCE_COLLECTED"
    assert same_score > _server_score(db_session_factory, diff["session_id"])


def test_real_ai_edge_cases_with_controlled_temp_fixtures(client, auth_headers_a, tmp_path: Path) -> None:
    blank = np.full((320, 320, 3), 128, dtype=np.uint8)
    cv2.imwrite(str(tmp_path / "no_face.jpg"), blank)
    (tmp_path / "corrupt.jpg").write_bytes(b"not-an-image")

    repo_root = Path(__file__).resolve().parents[2]
    a1 = cv2.imread(str(repo_root / "data" / "synthetic" / "person_a_1.jpg"))
    b1 = cv2.imread(str(repo_root / "data" / "synthetic" / "person_b_1.jpg"))
    assert a1 is not None and b1 is not None
    multi = np.hstack([cv2.resize(a1, (360, 480)), cv2.resize(b1, (240, 480))])
    cv2.imwrite(str(tmp_path / "multi_face.jpg"), multi)

    dark = np.clip(a1.astype(np.int16) - 185, 5, 255).astype(np.uint8)
    cv2.imwrite(str(tmp_path / "dark_face.jpg"), dark)
    cv2.imwrite(str(tmp_path / "valid_a.jpg"), a1)

    registry = FixtureRegistry(
        base_dir=tmp_path,
        allowed_map={
            "valid_a": "valid_a.jpg",
            "no_face": "no_face.jpg",
            "corrupt": "corrupt.jpg",
            "multi_face": "multi_face.jpg",
            "dark_face": "dark_face.jpg",
            "missing_file": "does_not_exist.jpg",
        },
    )
    adapter = RealAIVerificationAdapter(fixture_registry=registry, fixtures_enabled=True)
    client.app.dependency_overrides[get_verification_adapter] = lambda: adapter

    res_no = _run_verify_flow(client, auth_headers_a, "valid_a", "no_face")
    assert res_no["state"] == "MANUAL_REVIEW"
    assert res_no["verification_result"]["overall_status"] == "INSUFFICIENT_EVIDENCE"
    assert res_no["verification_result"]["face_detection"]["status"] == "FAIL"

    res_multi = _run_verify_flow(client, auth_headers_a, "valid_a", "multi_face")
    assert res_multi["verification_result"]["overall_status"] == "INSUFFICIENT_EVIDENCE"
    assert res_multi["verification_result"]["face_detection"]["status"] == "FAIL"

    res_corrupt = _run_verify_flow(client, auth_headers_a, "valid_a", "corrupt")
    assert res_corrupt["verification_result"]["overall_status"] == "INSUFFICIENT_EVIDENCE"
    assert res_corrupt["verification_result"]["reason"] == "INVALID_IMAGE"

    res_missing = _run_verify_flow(client, auth_headers_a, "valid_a", "missing_file")
    assert res_missing["verification_result"]["overall_status"] == "INSUFFICIENT_EVIDENCE"
    assert res_missing["verification_result"]["reason"] == "MISSING_FIXTURE"

    res_unsup = _run_verify_flow(client, auth_headers_a, "valid_a", "unknown_id")
    assert res_unsup["verification_result"]["reason"] == "UNSUPPORTED_FIXTURE_ID"

    res_trav = _run_verify_flow(client, auth_headers_a, "valid_a", "../etc/passwd")
    assert res_trav["verification_result"]["reason"] == "UNSUPPORTED_FIXTURE_ID"

    res_dark = _run_verify_flow(client, auth_headers_a, "valid_a", "dark_face")
    assert res_dark["verification_result"]["overall_status"] == "INSUFFICIENT_EVIDENCE"


def test_real_ai_model_loading_failure(client, auth_headers_a, tmp_path: Path) -> None:
    bad_adapter = RealAIVerificationAdapter(
        yunet_model_path=tmp_path / "missing_yunet.onnx",
        sface_model_path=tmp_path / "missing_sface.onnx",
        fixtures_enabled=True,
    )
    client.app.dependency_overrides[get_verification_adapter] = lambda: bad_adapter

    res = _run_verify_flow(client, auth_headers_a, "person_a_1", "person_a_2")
    assert res["state"] == "MANUAL_REVIEW"
    assert res["verification_result"]["overall_status"] == "PROCESSING_ERROR"
    assert res["verification_result"]["reason"] == "AI_PROCESSING_ERROR"
    assert "missing_yunet.onnx" not in res["verification_result"]["face_detection"]["detail"]
