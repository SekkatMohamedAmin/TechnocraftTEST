"""MiniFASNet passive anti-spoofing wrapper (behaviour, not an accuracy claim)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from ai.detection.face_detector import DetectedFace, FaceDetector
from ai.liveness.passive_pad import PassiveAntiSpoofing, crop_for_pad

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "ai" / "models"
FIXTURES = ROOT / "data" / "synthetic"
HAVE_PAD = (MODELS / "MiniFASNetV2.onnx").is_file() and (MODELS / "MiniFASNetV1SE.onnx").is_file()
needs_pad = pytest.mark.skipif(not HAVE_PAD, reason="MiniFASNet ONNX weights not downloaded (gitignored)")


def _face(bbox=(40.0, 40.0, 80.0, 80.0)) -> DetectedFace:
    return DetectedFace(bbox=bbox, score=0.99, landmarks_5pt=np.zeros((5, 2), np.float32), raw_row=np.zeros(15, np.float32))


def test_crop_clamps_scale_to_image_and_outputs_80px() -> None:
    img = np.zeros((200, 160, 3), np.uint8)
    out = crop_for_pad(img, (60, 80, 40, 40), scale=10.0)
    assert out.shape == (80, 80, 3)


def test_crop_shifts_box_inside_image_like_reference() -> None:
    """M2 regression: an off-centre face keeps a square crop (shifted, not clamped)."""
    img = np.zeros((640, 480, 3), np.uint8)
    img[:, :240] = 255  # left half white -> a shifted square crop contains both halves
    out = crop_for_pad(img, (20, 300, 80, 80), scale=4.0)
    assert out.shape == (80, 80, 3)
    # 4x box = 320px wide, shifted to start at x=0 -> covers x 0..320: ~75% white columns.
    white_cols = int((out[:, :, 0].mean(axis=0) > 128).sum())
    assert 55 <= white_cols <= 65


def test_crop_rejects_degenerate_box() -> None:
    with pytest.raises(ValueError):
        crop_for_pad(np.zeros((100, 100, 3), np.uint8), (10, 10, 0, 20), 2.7)


def test_missing_weights_fail_loudly(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        PassiveAntiSpoofing(tmp_path)


@needs_pad
def test_real_portraits_score_live_and_median_is_reported() -> None:
    pad = PassiveAntiSpoofing(MODELS)
    det = FaceDetector(MODELS / "face_detection_yunet_2023mar.onnx")
    frames = []
    for name in ("person_a_1.jpg", "person_a_2.jpg", "person_b_1.jpg"):
        img = cv2.imread(str(FIXTURES / name))
        frames.append((img, det.detect(img, target_size=(640, 640)).selected_face))
    res = pad.score_frames(frames)
    assert res.status == "OK" and len(res.frame_scores) == 3
    assert all(0.0 <= s <= 1.0 for s in res.frame_scores)
    assert res.live_score == pytest.approx(sorted(res.frame_scores)[1])
    # Behaviour check on genuine camera portraits (NOT an accuracy claim; no spoof data yet).
    assert res.live_score > 0.5


@needs_pad
def test_no_frames_and_invalid_image() -> None:
    pad = PassiveAntiSpoofing(MODELS)
    assert pad.score_frames([]).status == "NO_FRAMES"
    bad = pad.score_frames([(np.zeros((10, 10), np.uint8), _face())])
    assert bad.status == "ERROR" and bad.live_score is None
