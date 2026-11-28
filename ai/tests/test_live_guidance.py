"""Unit tests for real-time active-challenge live guidance."""

from __future__ import annotations

import numpy as np

from ai.detection.face_detector import DetectedFace, DetectionResult
from ai.liveness.active_challenge import ActiveChallengeConfig
from ai.liveness.live_guidance import evaluate_live_guidance_frame
from ai.quality.quality_assessor import QualityResult


class _FakeDetector:
    def __init__(self, result: DetectionResult) -> None:
        self._result = result

    def detect(self, image: np.ndarray, **kwargs) -> DetectionResult:
        return self._result


class _FakeQuality:
    def __init__(self, decision: str = "ACCEPTABLE", reason_codes: list[str] | None = None) -> None:
        self._decision = decision
        self._reasons = reason_codes or []

    def assess(self, image: np.ndarray, detection: DetectionResult) -> QualityResult:
        return QualityResult(decision=self._decision, metrics={}, reasons=self._reasons, latency_ms=1.0)


def _face_with_yaw(nose_x: float) -> DetectedFace:
    landmarks = np.array(
        [
            [100.0, 100.0],  # right eye
            [200.0, 100.0],  # left eye (midpoint x = 150, iod = 100)
            [nose_x, 140.0],
            [120.0, 175.0],
            [180.0, 175.0],
        ],
        dtype=np.float32,
    )
    return DetectedFace(
        bbox=(80.0, 60.0, 140.0, 160.0),
        score=0.95,
        landmarks_5pt=landmarks,
        raw_row=np.zeros(15, dtype=np.float32),
    )


def test_guidance_no_face() -> None:
    img = np.zeros((300, 300, 3), dtype=np.uint8)
    det = _FakeDetector(
        DetectionResult(
            status="NO_FACE",
            face_count=0,
            selected_face=None,
            faces=[],
            input_size=(300, 300),
            resize_mode="aspect_dynamic",
            latency_ms=1.0,
        )
    )
    res = evaluate_live_guidance_frame(img, "LEFT", det, _FakeQuality())
    assert res.face_detected is False
    assert res.hint == "NO_FACE"
    assert res.step_satisfied is False


def test_guidance_multiple_faces() -> None:
    img = np.zeros((300, 300, 3), dtype=np.uint8)
    det = _FakeDetector(
        DetectionResult(
            status="MULTIPLE_FACES",
            face_count=2,
            selected_face=None,
            faces=[],
            input_size=(300, 300),
            resize_mode="aspect_dynamic",
            latency_ms=1.0,
        )
    )
    res = evaluate_live_guidance_frame(img, "CENTER", det, _FakeQuality())
    assert res.face_count == 2
    assert res.hint == "MULTIPLE_FACES"
    assert res.step_satisfied is False


def test_guidance_move_closer_on_small_face() -> None:
    img = np.zeros((300, 300, 3), dtype=np.uint8)
    face = _face_with_yaw(150.0)
    det = _FakeDetector(
        DetectionResult(
            status="OK",
            face_count=1,
            selected_face=face,
            faces=[face],
            input_size=(300, 300),
            resize_mode="aspect_dynamic",
            latency_ms=1.0,
        )
    )
    res = evaluate_live_guidance_frame(img, "CENTER", det, _FakeQuality("RETAKE_REQUIRED", ["FACE_TOO_SMALL"]))
    assert res.hint == "MOVE_CLOSER"
    assert res.step_satisfied is False


def test_guidance_turn_more_and_step_complete() -> None:
    img = np.zeros((300, 300, 3), dtype=np.uint8)
    cfg = ActiveChallengeConfig(center_yaw_threshold=0.08, turn_yaw_threshold=0.20)

    # Ambiguous yaw (-0.12) when target is LEFT -> TURN_MORE
    face_mid = _face_with_yaw(138.0)
    res_mid = evaluate_live_guidance_frame(
        img,
        "LEFT",
        _FakeDetector(
            DetectionResult(
                status="OK",
                face_count=1,
                selected_face=face_mid,
                faces=[face_mid],
                input_size=(300, 300),
                resize_mode="aspect_dynamic",
                latency_ms=1.0,
            )
        ),
        _FakeQuality(),
        config=cfg,
    )
    assert res_mid.hint == "TURN_MORE"
    assert res_mid.step_satisfied is False

    # Clear LEFT yaw (-0.25) -> STEP_COMPLETE
    face_left = _face_with_yaw(125.0)
    res_ok = evaluate_live_guidance_frame(
        img,
        "LEFT",
        _FakeDetector(
            DetectionResult(
                status="OK",
                face_count=1,
                selected_face=face_left,
                faces=[face_left],
                input_size=(300, 300),
                resize_mode="aspect_dynamic",
                latency_ms=1.0,
            )
        ),
        _FakeQuality(),
        config=cfg,
    )
    assert res_ok.detected_pose == "LEFT"
    assert res_ok.hint == "STEP_COMPLETE"
    assert res_ok.step_satisfied is True
