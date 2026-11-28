"""Reproducibility, model integrity, and deterministic inference tests."""

from __future__ import annotations

import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest

from ai.liveness.active_challenge import ActiveChallengeResult, CenterFrame
from ai.models.manifest import MODEL_MANIFEST, verify_model_integrity
from ai.pipeline.biometric_pipeline import BiometricModels, run_kyc_pipeline
from ai.pipeline.decision_engine import DecisionPolicy

_MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
_SYNTHETIC_DIR = Path(__file__).resolve().parents[2] / "data" / "synthetic"


def test_real_model_manifest_integrity() -> None:
    info = verify_model_integrity(_MODELS_DIR, require_pad=True, strict=True)
    assert info["verified"] is True
    assert set(info["models"].keys()) == set(MODEL_MANIFEST.keys())
    for meta in info["models"].values():
        assert meta["verified"] is True


def test_tampered_model_fails_integrity_check(tmp_path: Path) -> None:
    yunet_dst = tmp_path / "face_detection_yunet_2023mar.onnx"
    shutil.copy2(_MODELS_DIR / "face_detection_yunet_2023mar.onnx", yunet_dst)
    shutil.copy2(_MODELS_DIR / "face_recognition_sface_2021dec.onnx", tmp_path / "face_recognition_sface_2021dec.onnx")

    # Corrupt first byte of YuNet
    data = bytearray(yunet_dst.read_bytes())
    data[0] ^= 0xFF
    yunet_dst.write_bytes(bytes(data))

    with pytest.raises(RuntimeError, match="Integrity mismatch"):
        verify_model_integrity(tmp_path, require_pad=False, strict=True)


def test_pipeline_deterministic_repeatability(monkeypatch, tmp_path: Path) -> None:
    models = BiometricModels.load(_MODELS_DIR, pad_enabled=True, verify_integrity=True, deterministic_cpu=True)
    assert models.reproducibility["models_verified"] is True
    assert models.reproducibility["deterministic_cpu"] is True

    id_img = cv2.imread(str(_SYNTHETIC_DIR / "person_a_1.jpg"))
    live_img = cv2.imread(str(_SYNTHETIC_DIR / "person_a_2.jpg"))
    assert id_img is not None and live_img is not None

    det_live = models.detector.detect(live_img)
    assert det_live.selected_face is not None
    emb_live = models.recognizer.extract_embedding(live_img, det_live.selected_face.raw_row)
    assert emb_live.embedding is not None

    def fake_challenge(*args, **kwargs):
        return ActiveChallengeResult(
            status="PASS",
            reason_codes=["CHALLENGE_PASSED"],
            expected_sequence=["LEFT", "CENTER"],
            observed_sequence=["LEFT", "CENTER"],
            sampled_frames=6,
            usable_frames=6,
            min_identity_consistency=0.95,
            reference_frame=live_img,
            latency_ms=5.0,
            center_frames=[
                CenterFrame(
                    image=live_img,
                    face=det_live.selected_face,
                    embedding=emb_live.embedding,
                    quality_decision="ACCEPTABLE",
                )
            ],
        )

    monkeypatch.setattr("ai.pipeline.biometric_pipeline.evaluate_active_challenge", fake_challenge)
    dummy_vid = tmp_path / "dummy.mp4"
    dummy_vid.write_bytes(b"")

    policy = DecisionPolicy()
    r1 = run_kyc_pipeline(id_img, dummy_vid, ["LEFT", "CENTER"], models, policy).to_dict()
    r2 = run_kyc_pipeline(id_img, dummy_vid, ["LEFT", "CENTER"], models, policy).to_dict()

    assert r1["decision"] == r2["decision"]
    assert r1["face_similarity"] == r2["face_similarity"]
    assert r1["liveness_score"] == r2["liveness_score"]
    assert r1["quality_score"] == r2["quality_score"]
    assert r1["reproducibility"] == r2["reproducibility"]
    assert np.isfinite(r1["face_similarity"])
