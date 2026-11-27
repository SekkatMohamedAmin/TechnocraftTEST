"""Unit and integration tests for face image quality assessment (ai/quality/)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from ai.detection.face_detector import DetectedFace, DetectionResult, FaceDetector, load_image
from ai.pipeline.match_experiment import match_image_pair
from ai.quality.quality_assessor import QualityAssessor
from ai.recognition.face_recognizer import FaceRecognizer

YUNET_PATH = Path("ai/models/face_detection_yunet_2023mar.onnx")
SFACE_PATH = Path("ai/models/face_recognition_sface_2021dec.onnx")
PERSON_A_1 = Path("data/synthetic/person_a_1.jpg")
PERSON_A_2 = Path("data/synthetic/person_a_2.jpg")


def _make_synthetic_detection(
    bbox: tuple[float, float, float, float] = (220.0, 200.0, 200.0, 240.0),
    roll_deg: float = 0.0,
    yaw_shift_px: float = 0.0,
    status: str = "OK",
) -> DetectionResult:
    x, y, w, h = bbox
    cx, cy = x + w * 0.5, y + h * 0.42
    iod = w * 0.42
    rad = np.deg2rad(roll_deg)
    dx = (iod * 0.5) * np.cos(rad)
    dy = (iod * 0.5) * np.sin(rad)

    re = [cx - dx, cy - dy]
    le = [cx + dx, cy + dy]
    nose = [cx + yaw_shift_px, cy + h * 0.14]
    rm = [cx - w * 0.18, cy + h * 0.30]
    lm_pt = [cx + w * 0.18, cy + h * 0.30]
    landmarks = np.array([re, le, nose, rm, lm_pt], dtype=np.float32)
    raw_row = np.zeros((15,), dtype=np.float32)
    raw_row[0:4] = [x, y, w, h]
    raw_row[4:14] = landmarks.reshape(-1)
    raw_row[14] = 0.95

    face = DetectedFace(bbox=bbox, score=0.95, landmarks_5pt=landmarks, raw_row=raw_row)
    return DetectionResult(
        status=status,
        face_count=1 if status == "OK" else 0,
        faces=[face] if status == "OK" else [],
        selected_face=face if status == "OK" else None,
        input_size=(640, 640),
        resize_mode="aspect_dynamic",
        latency_ms=1.0,
        error=None if status == "OK" else status,
    )


def _make_textured_face_canvas(brightness: int = 128, blur_ksize: int = 0) -> np.ndarray:
    rng = np.random.default_rng(42)
    img = np.full((640, 640, 3), brightness, dtype=np.uint8)
    # Deterministic sharp checkerboard + fine texture in face ROI
    patch = np.full((240, 200, 3), brightness, dtype=np.int16)
    for r in range(0, 240, 8):
        for c in range(0, 200, 8):
            delta = 25 if ((r // 8 + c // 8) % 2 == 0) else -25
            patch[r : r + 8, c : c + 8] += delta
    noise = rng.integers(-10, 11, size=patch.shape, dtype=np.int16)
    roi = np.clip(patch + noise, 0, 255).astype(np.uint8)
    if blur_ksize > 0:
        roi = cv2.GaussianBlur(roi, (blur_ksize, blur_ksize), sigmaX=12.0)
    img[200:440, 220:420] = roi
    return img


def test_invalid_no_face_and_multiple_faces() -> None:
    assessor = QualityAssessor()
    det_ok = _make_synthetic_detection()

    res_inv = assessor.assess(None, det_ok)  # type: ignore[arg-type]
    assert res_inv.decision == "RETAKE_REQUIRED"
    assert all(not m.measurable for m in res_inv.metrics.values())

    det_none = DetectionResult("NO_FACE", 0, [], None, (640, 640), "aspect_dynamic", 1.0, "No face")
    res_none = assessor.assess(_make_textured_face_canvas(), det_none)
    assert res_none.decision == "RETAKE_REQUIRED"
    assert all(not m.measurable for m in res_none.metrics.values())

    det_multi = DetectionResult("MULTIPLE_FACES", 2, [], None, (640, 640), "aspect_dynamic", 1.0, "2 faces")
    res_multi = assessor.assess(_make_textured_face_canvas(), det_multi)
    assert res_multi.decision == "RETAKE_REQUIRED"


def test_normal_deterministic_image_acceptable() -> None:
    assessor = QualityAssessor()
    img = _make_textured_face_canvas(brightness=128)
    det = _make_synthetic_detection()
    res = assessor.assess(img, det)
    assert res.decision == "ACCEPTABLE"
    assert all(m.status == "PASS" and m.measurable for m in res.metrics.values())


def test_very_small_bbox_triggers_retake() -> None:
    assessor = QualityAssessor()
    img = _make_textured_face_canvas(brightness=128)
    det_small = _make_synthetic_detection(bbox=(280.0, 280.0, 45.0, 55.0))
    res = assessor.assess(img, det_small)
    assert res.decision == "RETAKE_REQUIRED"
    assert res.metrics["bbox_dimensions"].status == "FAIL"


def test_blurry_image_triggers_retake() -> None:
    assessor = QualityAssessor()
    img_blur = _make_textured_face_canvas(brightness=128, blur_ksize=31)
    det = _make_synthetic_detection()
    res = assessor.assess(img_blur, det)
    assert res.decision == "RETAKE_REQUIRED"
    assert res.metrics["sharpness_laplacian"].status == "FAIL"


def test_dark_and_overexposed_images_trigger_retake() -> None:
    assessor = QualityAssessor()
    det = _make_synthetic_detection()

    res_dark = assessor.assess(_make_textured_face_canvas(brightness=20), det)
    assert res_dark.decision == "RETAKE_REQUIRED"
    assert res_dark.metrics["illumination_brightness"].status == "FAIL"

    res_bright = assessor.assess(_make_textured_face_canvas(brightness=245), det)
    assert res_bright.decision == "RETAKE_REQUIRED"
    assert res_bright.metrics["illumination_brightness"].status == "FAIL"


def test_rotated_face_and_clipped_boundary_trigger_retake() -> None:
    assessor = QualityAssessor()
    img = _make_textured_face_canvas(brightness=128)

    det_rot = _make_synthetic_detection(roll_deg=35.0)
    res_rot = assessor.assess(img, det_rot)
    assert res_rot.decision == "RETAKE_REQUIRED"
    assert res_rot.metrics["pose_roll_deg"].status == "FAIL"

    det_clip = _make_synthetic_detection(bbox=(-60.0, 200.0, 200.0, 240.0))
    res_clip = assessor.assess(img, det_clip)
    assert res_clip.decision == "RETAKE_REQUIRED"
    assert res_clip.metrics["face_visibility_boundary"].status == "FAIL"


def test_pipeline_quality_gate_and_diagnostic_override() -> None:
    detector = FaceDetector(YUNET_PATH)
    recognizer = FaceRecognizer(SFACE_PATH)
    assessor = QualityAssessor()

    img_a1, _ = load_image(PERSON_A_1)
    img_a2, _ = load_image(PERSON_A_2)
    assert img_a1 is not None and img_a2 is not None

    # Normal smoke test with quality gate enabled
    res_ok = match_image_pair(
        img_a1, img_a2, detector, recognizer, target_size=(640, 640), quality_assessor=assessor
    )
    assert res_ok.status == "OK"
    assert res_ok.quality_a is not None and res_ok.quality_b is not None

    # Darken img_a2 so detection may still work or quality fails -> must block SFace
    img_a2_dark = np.clip(img_a2.astype(np.int16) - 180, 10, 255).astype(np.uint8)
    det_dark = detector.detect(img_a2_dark, target_size=(640, 640))
    if det_dark.status == "OK":
        res_blocked = match_image_pair(
            img_a1, img_a2_dark, detector, recognizer, target_size=(640, 640), quality_assessor=assessor
        )
        assert res_blocked.status == "QUALITY_REJECTED"
        assert res_blocked.embedding_a is None

        res_diag = match_image_pair(
            img_a1,
            img_a2_dark,
            detector,
            recognizer,
            target_size=(640, 640),
            quality_assessor=assessor,
            allow_unacceptable_quality=True,
        )
        assert res_diag.status == "OK"
