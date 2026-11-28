"""Real-time UX coaching for active head-turn challenge recording.

This module provides frame-by-frame framing, quality, and pose-direction hints
(e.g. "move closer", "turn a bit more left", "hold steady") while the user
records a challenge video. It is strictly UX guidance and NEVER produces an
authoritative liveness or identity verification decision.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

import numpy as np

from ai.detection.face_detector import FaceDetector
from ai.liveness.active_challenge import ActiveChallengeConfig, ChallengeStep, classify_pose, compute_yaw_ratio
from ai.quality.quality_assessor import QualityAssessor

GuidanceHint = Literal[
    "NO_FACE",
    "MULTIPLE_FACES",
    "MOVE_CLOSER",
    "IMPROVE_LIGHTING",
    "TURN_LEFT",
    "TURN_RIGHT",
    "FACE_CENTER",
    "TURN_MORE",
    "HOLD_STEADY",
    "STEP_COMPLETE",
]


@dataclass(frozen=True)
class LiveGuidanceResult:
    """Real-time coaching feedback for a single preview frame."""

    face_detected: bool
    face_count: int
    quality_status: Literal["ACCEPTABLE", "REVIEW", "RETAKE_REQUIRED", "UNKNOWN"]
    yaw_ratio: Optional[float]
    detected_pose: Optional[str]
    target_step: ChallengeStep
    step_satisfied: bool
    hint: GuidanceHint
    message: str


def _direction_hint(target_step: ChallengeStep) -> tuple[GuidanceHint, str]:
    if target_step == "LEFT":
        return "TURN_LEFT", "Tournez légèrement la tête vers la gauche."
    if target_step == "RIGHT":
        return "TURN_RIGHT", "Tournez légèrement la tête vers la droite."
    return "FACE_CENTER", "Regardez droit vers la caméra."


def evaluate_live_guidance_frame(
    frame_bgr: np.ndarray,
    target_step: ChallengeStep,
    detector: FaceDetector,
    quality_assessor: QualityAssessor,
    config: Optional[ActiveChallengeConfig] = None,
) -> LiveGuidanceResult:
    """Evaluate one preview frame and return real-time coaching feedback."""
    cfg = config or ActiveChallengeConfig()
    det = detector.detect(frame_bgr, resize_mode="aspect_dynamic")

    if det.status == "MULTIPLE_FACES":
        return LiveGuidanceResult(
            face_detected=True,
            face_count=det.face_count,
            quality_status="UNKNOWN",
            yaw_ratio=None,
            detected_pose=None,
            target_step=target_step,
            step_satisfied=False,
            hint="MULTIPLE_FACES",
            message="Une seule personne doit apparaître dans le cadre.",
        )

    if det.status == "NO_FACE" or det.selected_face is None:
        return LiveGuidanceResult(
            face_detected=False,
            face_count=0,
            quality_status="UNKNOWN",
            yaw_ratio=None,
            detected_pose=None,
            target_step=target_step,
            step_satisfied=False,
            hint="NO_FACE",
            message="Placez votre visage dans le cadre.",
        )

    if det.status != "OK":
        return LiveGuidanceResult(
            face_detected=False,
            face_count=det.face_count,
            quality_status="UNKNOWN",
            yaw_ratio=None,
            detected_pose=None,
            target_step=target_step,
            step_satisfied=False,
            hint="NO_FACE",
            message="Image illisible. Ajustez la caméra.",
        )

    face = det.selected_face
    qual = quality_assessor.assess(frame_bgr, det)
    if qual.decision == "RETAKE_REQUIRED":
        reasons_text = " ".join(qual.reasons)
        if "FACE_TOO_SMALL" in reasons_text or "BBOX_TOO_SMALL" in reasons_text or "relative_face_size" in reasons_text:
            return LiveGuidanceResult(
                face_detected=True,
                face_count=1,
                quality_status=qual.decision,
                yaw_ratio=None,
                detected_pose=None,
                target_step=target_step,
                step_satisfied=False,
                hint="MOVE_CLOSER",
                message="Approchez-vous un peu de la caméra.",
            )
        if "TOO_DARK" in reasons_text or "OVEREXPOSED" in reasons_text or "BLURRY" in reasons_text or "illumination" in reasons_text or "sharpness" in reasons_text:
            return LiveGuidanceResult(
                face_detected=True,
                face_count=1,
                quality_status=qual.decision,
                yaw_ratio=None,
                detected_pose=None,
                target_step=target_step,
                step_satisfied=False,
                hint="IMPROVE_LIGHTING",
                message="Améliorez l'éclairage et restez stable.",
            )

    yaw = compute_yaw_ratio(face.landmarks_5pt, mirrored=cfg.frames_mirrored)
    if yaw is None:
        return LiveGuidanceResult(
            face_detected=True,
            face_count=1,
            quality_status=qual.decision,
            yaw_ratio=None,
            detected_pose=None,
            target_step=target_step,
            step_satisfied=False,
            hint="MOVE_CLOSER",
            message="Approchez-vous pour détecter vos repères faciaux.",
        )

    pose = classify_pose(yaw, cfg)
    if pose == target_step:
        return LiveGuidanceResult(
            face_detected=True,
            face_count=1,
            quality_status=qual.decision,
            yaw_ratio=round(yaw, 4),
            detected_pose=pose,
            target_step=target_step,
            step_satisfied=True,
            hint="STEP_COMPLETE",
            message="Parfait ! Maintenez cette position…",
        )

    if pose == "AMBIGUOUS":
        return LiveGuidanceResult(
            face_detected=True,
            face_count=1,
            quality_status=qual.decision,
            yaw_ratio=round(yaw, 4),
            detected_pose=pose,
            target_step=target_step,
            step_satisfied=False,
            hint="TURN_MORE",
            message="Tournez encore un peu la tête." if target_step != "CENTER" else "Revenez bien au centre.",
        )

    hint, msg = _direction_hint(target_step)
    return LiveGuidanceResult(
        face_detected=True,
        face_count=1,
        quality_status=qual.decision,
        yaw_ratio=round(yaw, 4),
        detected_pose=pose,
        target_step=target_step,
        step_satisfied=False,
        hint=hint,
        message=msg,
    )
