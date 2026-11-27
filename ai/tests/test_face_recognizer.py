"""Tests for FaceRecognizer (SFace CPU)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from ai.detection.face_detector import FaceDetector, load_image
from ai.recognition.face_recognizer import FaceRecognizer

YUNET_PATH = Path("ai/models/face_detection_yunet_2023mar.onnx")
SFACE_PATH = Path("ai/models/face_recognition_sface_2021dec.onnx")
PERSON_A_1 = Path("data/synthetic/person_a_1.jpg")


def test_invalid_model_path_raises() -> None:
    with pytest.raises(FileNotFoundError):
        FaceRecognizer("ai/models/nonexistent_sface.onnx")


def test_extract_embedding_valid_and_invalid() -> None:
    detector = FaceDetector(YUNET_PATH)
    recognizer = FaceRecognizer(SFACE_PATH)

    img, err = load_image(PERSON_A_1)
    assert err is None and img is not None
    det = detector.detect(img, target_size=(640, 640))
    assert det.status == "OK" and det.selected_face is not None

    emb_res = recognizer.extract_embedding(img, det.selected_face.raw_row)
    assert emb_res.status == "OK"
    assert emb_res.embedding is not None
    assert emb_res.embedding.shape == (128,)
    assert np.isclose(np.linalg.norm(emb_res.embedding), 1.0, atol=1e-4)

    bad_row = recognizer.extract_embedding(img, np.zeros((3,), dtype=np.float32))
    assert bad_row.status == "INVALID_INPUT"

    bad_img = recognizer.extract_embedding(np.zeros((10, 10), dtype=np.uint8), det.selected_face.raw_row)
    assert bad_img.status == "INVALID_INPUT"


def test_alignment_invariant_across_preprocessing_modes() -> None:
    detector = FaceDetector(YUNET_PATH)
    recognizer = FaceRecognizer(SFACE_PATH)
    img, _ = load_image(PERSON_A_1)
    assert img is not None

    det_native = detector.detect(img, target_size=None)
    det_dyn = detector.detect(img, target_size=(640, 640), resize_mode="aspect_dynamic")
    det_lb = detector.detect(img, target_size=(640, 640), resize_mode="letterbox")
    assert det_native.selected_face and det_dyn.selected_face and det_lb.selected_face

    e_nat = recognizer.extract_embedding(img, det_native.selected_face.raw_row).embedding
    e_dyn = recognizer.extract_embedding(img, det_dyn.selected_face.raw_row).embedding
    e_lb = recognizer.extract_embedding(img, det_lb.selected_face.raw_row).embedding
    assert e_nat is not None and e_dyn is not None and e_lb is not None

    assert float(np.dot(e_dyn, e_lb)) > 0.99
    assert float(np.dot(e_nat, e_dyn)) > 0.96
    assert float(np.dot(e_nat, e_lb)) > 0.96
