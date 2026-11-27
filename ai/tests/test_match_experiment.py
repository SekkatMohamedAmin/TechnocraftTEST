"""End-to-end Milestone 1 pair-matching tests (same person vs. different person)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai.detection.face_detector import FaceDetector, load_image
from ai.pipeline.match_experiment import match_image_pair
from ai.recognition.face_recognizer import FaceRecognizer

YUNET_PATH = Path("ai/models/face_detection_yunet_2023mar.onnx")
SFACE_PATH = Path("ai/models/face_recognition_sface_2021dec.onnx")
PERSON_A_1 = Path("data/synthetic/person_a_1.jpg")
PERSON_A_2 = Path("data/synthetic/person_a_2.jpg")
PERSON_B_1 = Path("data/synthetic/person_b_1.jpg")


@pytest.fixture(scope="module")
def models() -> tuple[FaceDetector, FaceRecognizer]:
    return FaceDetector(YUNET_PATH), FaceRecognizer(SFACE_PATH)


def test_same_person_vs_different_person_similarity(
    models: tuple[FaceDetector, FaceRecognizer],
) -> None:
    detector, recognizer = models
    img_a1, _ = load_image(PERSON_A_1)
    img_a2, _ = load_image(PERSON_A_2)
    img_b1, _ = load_image(PERSON_B_1)
    assert img_a1 is not None and img_a2 is not None and img_b1 is not None

    same_res = match_image_pair(img_a1, img_a2, detector, recognizer, target_size=(640, 640))
    diff_res = match_image_pair(img_a1, img_b1, detector, recognizer, target_size=(640, 640))

    assert same_res.status == "OK" and same_res.cosine_similarity is not None
    assert diff_res.status == "OK" and diff_res.cosine_similarity is not None
    assert same_res.cosine_similarity > diff_res.cosine_similarity
