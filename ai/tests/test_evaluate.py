"""Tests for the recognition evaluation framework (ROC, AUC, FAR, FRR, EER, splits)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from ai.detection.face_detector import FaceDetector
from ai.evaluation.evaluate import (
    compute_far_frr,
    compute_roc_auc_eer,
    discover_identity_folder,
    evaluate_identity_dataset,
    split_identities,
)
from ai.recognition.face_recognizer import FaceRecognizer


def test_split_identities_disjoint() -> None:
    id_map = {f"id_{i}": [Path(f"id_{i}_1.jpg"), Path(f"id_{i}_2.jpg")] for i in range(6)}
    cal, ev = split_identities(id_map, calibration_ratio=0.5, seed=42)
    assert set(cal.keys()).isdisjoint(set(ev.keys()))
    assert len(cal) + len(ev) == 6


def test_far_frr_and_roc_auc_eer_perfect_separation() -> None:
    genuine = [0.85, 0.88, 0.90, 0.92, 0.95]
    impostor = [0.05, 0.10, 0.12, 0.18, 0.22]

    m = compute_far_frr(genuine, impostor, threshold=0.5)
    assert m["far"] == 0.0
    assert m["frr"] == 0.0

    roc = compute_roc_auc_eer(genuine, impostor)
    assert roc["status"] == "OK"
    assert np.isclose(roc["auc"], 1.0)
    assert np.isclose(roc["eer"], 0.0)


def test_evaluate_dataset_reports_insufficient_data_on_3_images() -> None:
    detector = FaceDetector("ai/models/face_detection_yunet_2023mar.onnx")
    recognizer = FaceRecognizer("ai/models/face_recognition_sface_2021dec.onnx")
    identities = discover_identity_folder(Path("data/synthetic"))
    report = evaluate_identity_dataset(identities, detector, recognizer)

    assert report["identities_evaluated"] == 2
    assert report["sufficient_for_calibration"] is False
    assert report["roc_auc_eer"]["status"] == "INSUFFICIENT_DATA"
    assert report["roc_auc_eer"]["eer"] is None


def test_roc_eer_overlapping_distributions_and_threshold_direction() -> None:
    # 4 genuine: [0.4, 0.6, 0.8, 0.9]; 4 impostor: [0.1, 0.2, 0.5, 0.7]
    genuine = [0.4, 0.6, 0.8, 0.9]
    impostor = [0.1, 0.2, 0.5, 0.7]

    low_thr = compute_far_frr(genuine, impostor, threshold=0.3)
    high_thr = compute_far_frr(genuine, impostor, threshold=0.75)
    # Higher threshold must not increase FAR and must not decrease FRR
    assert high_thr["far"] <= low_thr["far"]
    assert high_thr["frr"] >= low_thr["frr"]

    roc = compute_roc_auc_eer(genuine, impostor)
    assert roc["status"] == "OK"
    assert 0.5 < roc["auc"] < 1.0
    assert 0.0 < roc["eer"] < 0.5


def test_pair_generation_counts_no_duplicates_or_omissions() -> None:
    detector = FaceDetector("ai/models/face_detection_yunet_2023mar.onnx")
    recognizer = FaceRecognizer("ai/models/face_recognition_sface_2021dec.onnx")
    identities = discover_identity_folder(Path("data/synthetic"))
    report = evaluate_identity_dataset(identities, detector, recognizer)

    # person_a has 2 images -> 1 genuine pair; person_b has 1 image -> 0 genuine; 2*1 = 2 impostor pairs
    pairs = report["pairs"]
    assert len(pairs) == 3
    pair_keys = {(p["path_a"], p["path_b"]) for p in pairs}
    assert len(pair_keys) == 3
