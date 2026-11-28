"""DEC-027: the demo liveness fallback is opt-in, labelled, and never reaches the step-up / login pipeline."""

from __future__ import annotations

import inspect
from pathlib import Path

import cv2
import numpy as np

from ai.detection.face_detector import FaceDetector, load_image
from ai.liveness.active_challenge import ActiveChallengeConfig, evaluate_active_challenge
from ai.pipeline.biometric_pipeline import run_kyc_pipeline, run_step_up_pipeline
from ai.recognition.face_recognizer import FaceRecognizer

_REPO_ROOT = Path(__file__).resolve().parents[2]
_YUNET = _REPO_ROOT / "ai" / "models" / "face_detection_yunet_2023mar.onnx"
_SFACE = _REPO_ROOT / "ai" / "models" / "face_recognition_sface_2021dec.onnx"
_PERSON_A_1 = _REPO_ROOT / "data" / "synthetic" / "person_a_1.jpg"


def _static_photo_video(tmp_path: Path) -> Path:
    img, _ = load_image(_PERSON_A_1)
    canvas = np.full((480, 480, 3), 128, dtype=np.uint8)
    canvas[20:460, 20:460] = cv2.resize(img, (440, 440), interpolation=cv2.INTER_AREA)
    path = tmp_path / "static.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30.0, (480, 480))
    try:
        for _ in range(66):
            writer.write(canvas)
    finally:
        writer.release()
    return path


def _evaluate(path: Path, **cfg):
    return evaluate_active_challenge(path, ["LEFT", "CENTER", "RIGHT", "CENTER"], detector=FaceDetector(_YUNET),
                                     recognizer=FaceRecognizer(_SFACE), config=ActiveChallengeConfig(**cfg))


def test_default_config_still_fails_a_static_photo(tmp_path) -> None:
    res = _evaluate(_static_photo_video(tmp_path))
    assert ActiveChallengeConfig().demo_bypass is False
    assert res.status == "FAIL" and "DEMO_BYPASS" not in res.reason_codes and res.reference_frame is None


def test_demo_bypass_passes_but_is_labelled_with_the_real_failure(tmp_path) -> None:
    res = _evaluate(_static_photo_video(tmp_path), demo_bypass=True)
    assert res.status == "PASS"
    assert res.reason_codes[0] == "DEMO_BYPASS" and "CHALLENGE_INCOMPLETE" in res.reason_codes
    assert res.reference_frame is not None  # the face match still runs on a real frame


def test_only_the_onboarding_pipeline_accepts_the_flag() -> None:
    assert "demo_liveness_bypass" in inspect.signature(run_kyc_pipeline).parameters
    assert "demo_liveness_bypass" not in inspect.signature(run_step_up_pipeline).parameters
