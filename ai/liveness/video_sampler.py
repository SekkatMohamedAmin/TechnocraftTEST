"""CPU-efficient video frame sampling and redundant-frame analysis for 3-5s captures."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Sequence

import cv2
import numpy as np


@dataclass(frozen=True)
class FrameSampleResult:
    """Result of uniform frame sampling and consecutive-frame redundancy check."""

    requested_count: int
    total_frames: int
    sampled_indices: list[int]
    kept_indices: list[int]
    redundant_count: int
    mean_adjacent_mad: float
    latency_ms: float


def sample_frames_from_sequence(
    frames: Sequence[np.ndarray],
    num_samples: int = 5,
    redundancy_mad_threshold: float = 1.5,
) -> FrameSampleResult:
    """Uniformly sample `num_samples` frames and flag near-identical consecutive frames.

    Does NOT claim temporal liveness; only reduces redundant CPU work.
    """
    t0 = time.perf_counter()
    if num_samples <= 0:
        raise ValueError(f"num_samples must be positive, got {num_samples}")
    total = len(frames)
    if total == 0:
        raise ValueError("frames sequence must not be empty")

    count = min(num_samples, total)
    if count == 1:
        indices = [total // 2]
    else:
        indices = [int(round(i)) for i in np.linspace(0, total - 1, count)]

    kept: list[int] = []
    mads: list[float] = []
    prev_gray: np.ndarray | None = None
    redundant = 0

    for idx in indices:
        frame = frames[idx]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)
        if prev_gray is None:
            kept.append(idx)
            prev_gray = small
        else:
            mad = float(np.mean(np.abs(small.astype(np.float32) - prev_gray.astype(np.float32))))
            mads.append(mad)
            if mad < redundancy_mad_threshold:
                redundant += 1
            else:
                kept.append(idx)
                prev_gray = small

    mean_mad = float(np.mean(mads)) if mads else 0.0
    return FrameSampleResult(
        requested_count=num_samples,
        total_frames=total,
        sampled_indices=indices,
        kept_indices=kept,
        redundant_count=redundant,
        mean_adjacent_mad=round(mean_mad, 4),
        latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
    )
