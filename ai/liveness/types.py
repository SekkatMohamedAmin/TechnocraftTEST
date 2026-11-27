"""Data structures and abstract interface for passive liveness models."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Protocol

import numpy as np


@dataclass(frozen=True)
class LivenessPrediction:
    """Raw and interpretable model output (distinct from verified KYC liveness)."""

    status: str  # "OK" | "INVALID_INPUT" | "MODEL_UNAVAILABLE" | "ERROR"
    raw_logits: Optional[list[float]]
    probabilities: Optional[dict[str, float]]
    live_score: Optional[float]
    predicted_label: Optional[str]  # Model-level label only, NOT verified liveness
    is_verified_liveness: bool  # Always False for single-model passive PoC
    latency_ms: float
    error: Optional[str] = None


class PassiveLivenessBackend(Protocol):
    """Protocol for CPU-only passive anti-spoofing backends."""

    model_path: Path

    def predict_crop(self, face_crop: np.ndarray) -> LivenessPrediction:
        """Run inference on a face crop and return raw + interpretable scores."""
        ...


def validate_liveness_crop(
    face_crop: object, expected_size: tuple[int, int] | None = None
) -> Optional[str]:
    """Validate a BGR face crop before preprocessing."""
    if not isinstance(face_crop, np.ndarray):
        return f"Expected numpy.ndarray, got {type(face_crop).__name__}"
    if face_crop.ndim != 3 or face_crop.shape[2] != 3:
        return f"Expected 3-channel BGR crop (H, W, 3), got shape {face_crop.shape}"
    if face_crop.dtype != np.uint8:
        return f"Expected uint8 dtype, got {face_crop.dtype}"
    if face_crop.shape[0] <= 0 or face_crop.shape[1] <= 0:
        return f"Crop has zero dimension: {face_crop.shape}"
    if expected_size is not None:
        ew, eh = expected_size
        if face_crop.shape[1] != ew or face_crop.shape[0] != eh:
            return f"Expected dimensions ({eh}, {ew}, 3), got {face_crop.shape}"
    return None
