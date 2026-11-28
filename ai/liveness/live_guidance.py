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
    "CENTER_FACE",
    "MOVE_CLOSER",
    "MOVE_BACK",
    "IMPROVE_LIGHTING",
    "LEVEL_HEAD",
    "TURN_LESS",
    "WRONG_DIRECTION",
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
    pose_progress: float = 0.0


def _direction_hint(target_step: ChallengeStep) -> tuple[GuidanceHint, str]:
    if target_step == "LEFT":
        return "TURN_LEFT", "Tournez modérément la tête dans le sens indiqué."
    if target_step == "RIGHT":
        return "TURN_RIGHT", "Tournez modérément la tête dans le sens indiqué."
    return "FACE_CENTER", "Regardez bien face à la caméra."


def _compute_pose_progress(
    yaw: Optional[float],
    target_step: ChallengeStep,
    cfg: ActiveChallengeConfig,
) -> float:
    if yaw is None:
        return 0.0
    if target_step == "CENTER":
        excess = abs(yaw) - cfg.center_yaw_threshold
        if excess <= 0.0:
            return 1.0
        span = max(1e-3, cfg.turn_yaw_threshold - cfg.center_yaw_threshold)
        return round(max(0.0, 1.0 - (excess / span)), 3)
    signed = -yaw if target_step == "LEFT" else yaw
    if signed <= 0.0:
        return 0.0
    return round(min(1.0, signed / max(1e-3, cfg.turn_yaw_threshold)), 3)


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
            message="Placez votre visage dans l'ovale.",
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
    yaw = compute_yaw_ratio(face.landmarks_5pt, mirrored=cfg.frames_mirrored)
    pose = classify_pose(yaw, cfg) if yaw is not None else None
    yaw_out = round(yaw, 4) if yaw is not None else None
    progress = _compute_pose_progress(yaw, target_step, cfg)

    if qual.decision == "RETAKE_REQUIRED":
        metrics = qual.metrics
        vis_m = metrics.get("face_visibility_boundary")
        rel_m = metrics.get("relative_face_size")
        bbox_m = metrics.get("bbox_dimensions")
        bright_m = metrics.get("illumination_brightness")
        sharp_m = metrics.get("sharpness_laplacian")
        roll_m = metrics.get("pose_roll_deg")
        yaw_m = metrics.get("pose_yaw_proxy")

        def _make_quality_issue(hint: GuidanceHint, message: str, keep_progress: float = 0.0) -> LiveGuidanceResult:
            return LiveGuidanceResult(
                face_detected=True,
                face_count=1,
                quality_status=qual.decision,
                yaw_ratio=yaw_out,
                detected_pose=pose,
                target_step=target_step,
                step_satisfied=False,
                hint=hint,
                message=message,
                pose_progress=keep_progress,
            )

        if vis_m is not None and vis_m.status == "FAIL":
            return _make_quality_issue("CENTER_FACE", "Centrez votre visage dans l'ovale.")
        if rel_m is not None and rel_m.status == "FAIL":
            if "too close" in rel_m.explanation.lower():
                return _make_quality_issue("MOVE_BACK", "Éloignez-vous légèrement de la caméra.")
            return _make_quality_issue("MOVE_CLOSER", "Approchez-vous un peu de la caméra.")
        if bbox_m is not None and bbox_m.status == "FAIL":
            return _make_quality_issue("MOVE_CLOSER", "Approchez-vous un peu de la caméra.")
        if bright_m is not None and bright_m.status == "FAIL":
            if "overexposed" in bright_m.explanation.lower():
                return _make_quality_issue("IMPROVE_LIGHTING", "Lumière trop forte : évitez le contre-jour.")
            return _make_quality_issue("IMPROVE_LIGHTING", "Éclairage insuffisant : placez-vous face à la lumière.")
        if yaw_m is not None and yaw_m.status == "FAIL":
            return _make_quality_issue("TURN_LESS", "Rotation excessive : tournez modérément (~30°).", progress)
        if roll_m is not None and roll_m.status == "FAIL":
            return _make_quality_issue("LEVEL_HEAD", "Gardez la tête droite sans la pencher.")
        if sharp_m is not None and sharp_m.status == "FAIL":
            return _make_quality_issue("HOLD_STEADY", "Image floue : restez stable un instant.", progress)
        reasons_text = " ".join(qual.reasons)
        if "FACE_TOO_SMALL" in reasons_text or "BBOX_TOO_SMALL" in reasons_text:
            return _make_quality_issue("MOVE_CLOSER", "Approchez-vous un peu de la caméra.")
        if "TOO_DARK" in reasons_text or "OVEREXPOSED" in reasons_text:
            return _make_quality_issue("IMPROVE_LIGHTING", "Améliorez l'éclairage et restez stable.")

    if yaw is None or pose is None:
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

    if pose == target_step:
        return LiveGuidanceResult(
            face_detected=True,
            face_count=1,
            quality_status=qual.decision,
            yaw_ratio=yaw_out,
            detected_pose=pose,
            target_step=target_step,
            step_satisfied=True,
            hint="STEP_COMPLETE",
            message="Parfait ! Gardez le visage bien centré…"
            if target_step == "CENTER"
            else "Parfait ! Maintenez cette position…",
            pose_progress=1.0,
        )

    opposite_turn = (
        (target_step == "LEFT" and (pose == "RIGHT" or yaw >= cfg.center_yaw_threshold))
        or (target_step == "RIGHT" and (pose == "LEFT" or yaw <= -cfg.center_yaw_threshold))
    )
    if opposite_turn:
        return LiveGuidanceResult(
            face_detected=True,
            face_count=1,
            quality_status=qual.decision,
            yaw_ratio=yaw_out,
            detected_pose=pose,
            target_step=target_step,
            step_satisfied=False,
            hint="WRONG_DIRECTION",
            message="Côté opposé : tournez la tête vers la flèche indiquée.",
            pose_progress=0.0,
        )

    if pose == "AMBIGUOUS":
        return LiveGuidanceResult(
            face_detected=True,
            face_count=1,
            quality_status=qual.decision,
            yaw_ratio=yaw_out,
            detected_pose=pose,
            target_step=target_step,
            step_satisfied=False,
            hint="TURN_MORE",
            message="Tournez encore un peu la tête." if target_step != "CENTER" else "Revenez bien au centre.",
            pose_progress=progress,
        )

    hint, msg = _direction_hint(target_step)
    return LiveGuidanceResult(
        face_detected=True,
        face_count=1,
        quality_status=qual.decision,
        yaw_ratio=yaw_out,
        detected_pose=pose,
        target_step=target_step,
        step_satisfied=False,
        hint=hint,
        message=msg,
        pose_progress=progress,
    )
