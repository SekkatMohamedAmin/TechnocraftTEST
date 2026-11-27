"""Expanded tests for FaceDetector (YuNet CPU) across aspect ratios, scales, and edge cases."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from ai.detection.face_detector import FaceDetector, load_image

YUNET_PATH = Path("ai/models/face_detection_yunet_2023mar.onnx")
PERSON_A_1 = Path("data/synthetic/person_a_1.jpg")
PERSON_A_2 = Path("data/synthetic/person_a_2.jpg")
PERSON_B_1 = Path("data/synthetic/person_b_1.jpg")


@pytest.fixture(scope="module")
def detector() -> FaceDetector:
    return FaceDetector(YUNET_PATH)


def test_invalid_model_path_raises() -> None:
    with pytest.raises(FileNotFoundError):
        FaceDetector("ai/models/nonexistent_model.onnx")


@pytest.mark.parametrize("img_path", [PERSON_A_1, PERSON_A_2, PERSON_B_1])
def test_aspect_preserving_detects_all_resolutions_and_aspect_ratios(
    detector: FaceDetector, img_path: Path
) -> None:
    img, err = load_image(img_path)
    assert err is None and img is not None

    for mode in ("aspect_dynamic", "letterbox"):
        res_320 = detector.detect(img, target_size=(320, 320), resize_mode=mode)  # type: ignore[arg-type]
        assert res_320.status == "OK", f"Failed at 320 ({mode}) for {img_path}: {res_320.error}"
        assert res_320.selected_face is not None

        res_640 = detector.detect(img, target_size=(640, 640), resize_mode=mode)  # type: ignore[arg-type]
        assert res_640.status == "OK"
        assert res_640.selected_face is not None


def test_squash_distortion_reproduces_320_failure_on_tall_portrait(
    detector: FaceDetector,
) -> None:
    img_b, _ = load_image(PERSON_B_1)
    assert img_b is not None
    # person_b_1.jpg is 970x2204 (ar=0.440); squashing to 320x320 drops score below 0.90
    res_squash = detector.detect(img_b, target_size=(320, 320), resize_mode="squash")
    assert res_squash.status == "NO_FACE"


def test_small_face_in_large_canvas(detector: FaceDetector) -> None:
    img_a, _ = load_image(PERSON_A_1)
    assert img_a is not None
    small = cv2.resize(img_a, (160, 200), interpolation=cv2.INTER_AREA)
    canvas = np.full((640, 640, 3), 200, dtype=np.uint8)
    canvas[220:420, 240:400] = small

    res = detector.detect(canvas, target_size=(640, 640), resize_mode="aspect_dynamic")
    assert res.status == "OK"
    assert res.selected_face is not None


def test_large_cropped_face(detector: FaceDetector) -> None:
    img_a, _ = load_image(PERSON_A_1)
    assert img_a is not None
    res_orig = detector.detect(img_a, target_size=(640, 640))
    assert res_orig.selected_face is not None
    x, y, w, h = [int(v) for v in res_orig.selected_face.bbox]
    pad = 40
    crop = img_a[max(0, y - pad) : y + h + pad, max(0, x - pad) : x + w + pad]

    res_large = detector.detect(crop, target_size=(640, 640))
    assert res_large.status == "OK"
    assert res_large.selected_face is not None


def test_invalid_images(detector: FaceDetector) -> None:
    assert detector.detect(None).status == "INVALID_IMAGE"  # type: ignore[arg-type]
    assert detector.detect(np.zeros((0, 0, 3), dtype=np.uint8)).status == "INVALID_IMAGE"
    assert detector.detect(np.zeros((100, 100), dtype=np.uint8)).status == "INVALID_IMAGE"
    assert detector.detect(np.zeros((100, 100, 3), dtype=np.float32)).status == "INVALID_IMAGE"

    img_missing, err = load_image("data/synthetic/does_not_exist.jpg")
    assert img_missing is None and err is not None


def test_no_detected_face_and_severe_blur(detector: FaceDetector) -> None:
    blank = np.full((320, 320, 3), 128, dtype=np.uint8)
    res_blank = detector.detect(blank, target_size=(320, 320))
    assert res_blank.status == "NO_FACE"
    assert res_blank.selected_face is None

    img_a, _ = load_image(PERSON_A_1)
    assert img_a is not None
    heavily_blurred = cv2.GaussianBlur(img_a, (101, 101), sigmaX=45)
    res_blur = detector.detect(heavily_blurred, target_size=(640, 640))
    assert res_blur.status == "NO_FACE"


def test_multiple_faces_not_silently_selected(detector: FaceDetector) -> None:
    img_a, _ = load_image(PERSON_A_1)
    img_b, _ = load_image(PERSON_B_1)
    assert img_a is not None and img_b is not None

    a_resized = cv2.resize(img_a, (360, 480))
    b_resized = cv2.resize(img_b, (240, 480))
    composite = np.hstack([a_resized, b_resized])

    res = detector.detect(composite, target_size=(640, 640))
    assert res.status == "MULTIPLE_FACES"
    assert res.face_count >= 2
    assert res.selected_face is None


def test_coordinate_mapping_roundtrip_and_letterbox_consistency(
    detector: FaceDetector,
) -> None:
    from ai.detection.face_detector import preprocess_for_detection

    img_a, _ = load_image(PERSON_A_1)  # 910x1137
    assert img_a is not None
    orig_h, orig_w = img_a.shape[:2]

    # 1. Exact inverse-scaling math for preprocess_for_detection
    for mode in ("aspect_dynamic", "letterbox"):
        _, input_sz, sx, sy = preprocess_for_detection(img_a, (320, 320), resize_mode=mode)  # type: ignore[arg-type]
        assert np.isclose(sx, sy, atol=0.01)
        if mode == "aspect_dynamic":
            assert input_sz == (256, 320)
        else:
            assert input_sz == (320, 320)

    # 2. Detector round-trip consistency: aspect_dynamic vs letterbox at 320, and 640 vs native
    res_native = detector.detect(img_a, target_size=None)
    res_dyn_320 = detector.detect(img_a, target_size=(320, 320), resize_mode="aspect_dynamic")
    res_lb_320 = detector.detect(img_a, target_size=(320, 320), resize_mode="letterbox")
    res_dyn_640 = detector.detect(img_a, target_size=(640, 640), resize_mode="aspect_dynamic")

    assert res_native.selected_face is not None
    assert res_dyn_320.selected_face is not None
    assert res_lb_320.selected_face is not None
    assert res_dyn_640.selected_face is not None

    # Same scale (aspect_dynamic vs letterbox at 320) must agree closely
    np.testing.assert_allclose(
        res_dyn_320.selected_face.landmarks_5pt, res_lb_320.selected_face.landmarks_5pt, atol=3.0
    )
    # 640 vs native must agree within 2% of image dimensions
    tol_px = 0.02 * max(orig_w, orig_h)
    np.testing.assert_allclose(res_dyn_640.selected_face.bbox, res_native.selected_face.bbox, atol=tol_px)
    np.testing.assert_allclose(
        res_dyn_640.selected_face.landmarks_5pt, res_native.selected_face.landmarks_5pt, atol=tol_px
    )


def test_consecutive_mixed_dimensions_and_landscape(detector: FaceDetector) -> None:
    img_portrait, _ = load_image(PERSON_A_1)  # 910x1137
    img_tall, _ = load_image(PERSON_B_1)  # 970x2204
    assert img_portrait is not None and img_tall is not None

    # Create a landscape canvas (1280x720) with the portrait centered
    landscape = np.full((720, 1280, 3), 180, dtype=np.uint8)
    resized_p = cv2.resize(img_portrait, (560, 700), interpolation=cv2.INTER_AREA)
    landscape[10:710, 360:920] = resized_p

    r1 = detector.detect(img_portrait, target_size=(640, 640))
    r2 = detector.detect(landscape, target_size=(640, 640))
    r3 = detector.detect(img_tall, target_size=(320, 320))

    assert r1.status == "OK" and r1.input_size == (512, 640)
    assert r2.status == "OK" and r2.input_size == (640, 360)
    assert r3.status == "OK" and r3.input_size == (141, 320)
