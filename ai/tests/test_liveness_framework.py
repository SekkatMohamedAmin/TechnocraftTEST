"""Tests for liveness validation, PAD evaluation metrics, and CPU video sampling."""

from __future__ import annotations

import numpy as np
import pytest

from ai.liveness.evaluation import compute_pad_metrics
from ai.liveness.types import LivenessPrediction, validate_liveness_crop
from ai.liveness.video_sampler import sample_frames_from_sequence


def test_liveness_crop_validation_and_dimensions() -> None:
    valid = np.zeros((80, 80, 3), dtype=np.uint8)
    assert validate_liveness_crop(valid, expected_size=(80, 80)) is None

    assert validate_liveness_crop(None) is not None
    assert validate_liveness_crop(np.zeros((80, 80), dtype=np.uint8)) is not None
    assert validate_liveness_crop(np.zeros((80, 80, 3), dtype=np.float32)) is not None
    assert validate_liveness_crop(np.zeros((0, 0, 3), dtype=np.uint8)) is not None
    assert validate_liveness_crop(np.zeros((64, 64, 3), dtype=np.uint8), expected_size=(80, 80)) is not None


def test_liveness_prediction_distinguishes_model_output_from_verified_liveness() -> None:
    pred = LivenessPrediction(
        status="MODEL_UNAVAILABLE",
        raw_logits=None,
        probabilities=None,
        live_score=None,
        predicted_label=None,
        is_verified_liveness=False,
        latency_ms=0.0,
        error="No legally cleared anti-spoofing weights loaded.",
    )
    assert pred.is_verified_liveness is False
    assert pred.status == "MODEL_UNAVAILABLE"


def test_pad_metrics_apcer_bpcer_acer() -> None:
    bonafide = [0.80, 0.85, 0.90, 0.40]  # 1/4 < 0.5 -> BPCER = 0.25
    attack = [0.10, 0.20, 0.60, 0.30]    # 1/4 >= 0.5 -> APCER = 0.25
    m = compute_pad_metrics(bonafide, attack, threshold=0.5)
    assert m["apcer"] == 0.25
    assert m["bpcer"] == 0.25
    assert m["acer"] == 0.25

    with pytest.raises(ValueError):
        compute_pad_metrics([], attack, 0.5)
    with pytest.raises(ValueError):
        compute_pad_metrics([np.nan], attack, 0.5)


@pytest.mark.parametrize("num_samples", [1, 3, 5, 10])
def test_video_frame_sampling_counts_and_redundancy(num_samples: int) -> None:
    rng = np.random.default_rng(7)
    # 90 frames (3s @ 30fps) with varying motion
    varying_frames = [rng.integers(0, 255, size=(240, 240, 3), dtype=np.uint8) for _ in range(90)]
    res_var = sample_frames_from_sequence(varying_frames, num_samples=num_samples)
    assert len(res_var.sampled_indices) == num_samples
    assert res_var.redundant_count == 0
    assert len(res_var.kept_indices) == num_samples

    # Static frozen frames (e.g. photo held still) -> flags redundant frames when num_samples > 1
    static_frame = rng.integers(0, 255, size=(240, 240, 3), dtype=np.uint8)
    frozen_frames = [static_frame.copy() for _ in range(90)]
    res_frozen = sample_frames_from_sequence(frozen_frames, num_samples=num_samples)
    assert res_frozen.redundant_count == max(0, num_samples - 1)
    assert len(res_frozen.kept_indices) == 1
