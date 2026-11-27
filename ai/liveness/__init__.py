"""Passive liveness interfaces, video frame sampling, and PAD evaluation metrics.

Note: No pretrained anti-spoofing weights are bundled or loaded by default until
commercial weight provenance is cleared by legal review (see docs/LIVENESS_RESEARCH.md).
"""

from ai.liveness.evaluation import compute_pad_metrics
from ai.liveness.types import LivenessPrediction, PassiveLivenessBackend
from ai.liveness.video_sampler import FrameSampleResult, sample_frames_from_sequence

__all__ = [
    "FrameSampleResult",
    "LivenessPrediction",
    "PassiveLivenessBackend",
    "compute_pad_metrics",
    "sample_frames_from_sequence",
]
