"""Presentation Attack Detection (PAD) evaluation metrics: APCER, BPCER, ACER."""

from __future__ import annotations

from typing import Any

import numpy as np


def compute_pad_metrics(
    bonafide_scores: list[float],
    attack_scores: list[float],
    threshold: float,
) -> dict[str, Any]:
    """Compute APCER, BPCER, and ACER at a given liveness-score threshold.

    Higher score = more likely live (bonafide).
    - APCER: fraction of attack presentations with score >= threshold.
    - BPCER: fraction of bonafide presentations with score < threshold.
    - ACER: (APCER + BPCER) / 2.
    """
    if not bonafide_scores or not attack_scores:
        raise ValueError("Both bonafide_scores and attack_scores must be non-empty.")

    bona = np.asarray(bonafide_scores, dtype=np.float64)
    atk = np.asarray(attack_scores, dtype=np.float64)
    if not (np.all(np.isfinite(bona)) and np.all(np.isfinite(atk))):
        raise ValueError("Scores must be finite.")

    apcer = float(np.mean(atk >= threshold))
    bpcer = float(np.mean(bona < threshold))
    acer = 0.5 * (apcer + bpcer)
    return {
        "threshold": round(threshold, 4),
        "apcer": round(apcer, 4),
        "bpcer": round(bpcer, 4),
        "acer": round(acer, 4),
        "bonafide_count": int(bona.size),
        "attack_count": int(atk.size),
    }
