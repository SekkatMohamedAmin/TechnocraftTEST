"""Biometric decision engine (spec section 11): combine face match, liveness and quality.

    IF   face_similarity >= match_threshold
    AND  liveness_score  >= liveness_threshold
    AND  quality_score   >= minimum_quality
    THEN PASS  ELSE FAIL   (low-quality / unmeasurable evidence -> RETRY, per spec 8.3)

All thresholds are configuration, not constants in code. Until the team dataset exists they are
UNCALIBRATED: `match_threshold` is OpenCV's published SFace value, `liveness_threshold` is the
MiniFASNet softmax midpoint, `minimum_quality` maps to "no FAIL metric". Rules are evaluated in a
fixed order so the reason is deterministic: evidence -> quality -> liveness -> match.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional

Decision = Literal["PASS", "FAIL", "RETRY"]


@dataclass(frozen=True)
class DecisionPolicy:
    match_threshold: float = 0.363
    liveness_threshold: float = 0.5
    minimum_quality: float = 0.5
    calibrated: bool = False  # flips to True only when thresholds come from an evaluation run

    def __post_init__(self) -> None:
        for name in ("match_threshold", "liveness_threshold", "minimum_quality"):
            value = getattr(self, name)
            if not (0.0 <= value <= 1.0):
                raise ValueError(f"{name} must be within [0, 1], got {value}")


@dataclass(frozen=True)
class DecisionInputs:
    face_similarity: Optional[float]
    liveness_score: Optional[float]
    quality_score: Optional[float]
    # Hard evidence problems detected upstream (e.g. NO_FACE_ID, VIDEO_TOO_SHORT); force RETRY.
    blocking_reasons: list[str] = field(default_factory=list)
    # Hard liveness failures (e.g. challenge not performed); force FAIL regardless of score.
    liveness_failures: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DecisionResult:
    decision: Decision
    reason: str
    face_similarity: Optional[float]
    liveness_score: Optional[float]
    quality_score: Optional[float]
    thresholds: dict[str, float]
    calibrated: bool

    def to_dict(self) -> dict:
        """Spec section 6.1 JSON shape (+ thresholds for explainability)."""
        return {
            "decision": self.decision,
            "face_similarity": self.face_similarity,
            "liveness_score": self.liveness_score,
            "quality_score": self.quality_score,
            "reason": self.reason,
            "thresholds": dict(self.thresholds),
            "thresholds_calibrated": self.calibrated,
        }


def decide(inputs: DecisionInputs, policy: DecisionPolicy = DecisionPolicy()) -> DecisionResult:
    def result(decision: Decision, reason: str) -> DecisionResult:
        return DecisionResult(
            decision=decision,
            reason=reason,
            face_similarity=inputs.face_similarity,
            liveness_score=inputs.liveness_score,
            quality_score=inputs.quality_score,
            thresholds={
                "match": policy.match_threshold,
                "liveness": policy.liveness_threshold,
                "quality": policy.minimum_quality,
            },
            calibrated=policy.calibrated,
        )

    if inputs.liveness_failures:
        return result("FAIL", f"LIVENESS_FAIL:{inputs.liveness_failures[0]}")
    if inputs.blocking_reasons:
        return result("RETRY", inputs.blocking_reasons[0])
    if inputs.quality_score is None or inputs.quality_score < policy.minimum_quality:
        return result("RETRY", "LOW_QUALITY")
    if inputs.liveness_score is None:
        return result("RETRY", "LIVENESS_NOT_MEASURABLE")
    if inputs.liveness_score < policy.liveness_threshold:
        return result("FAIL", "LIVENESS_FAIL")
    if inputs.face_similarity is None:
        return result("RETRY", "MATCH_NOT_MEASURABLE")
    if inputs.face_similarity < policy.match_threshold:
        return result("FAIL", "FACE_MISMATCH")
    return result("PASS", "MATCH")
