"""Independent, CPU-efficient face image quality assessment.

Evaluates whether a detected face image is suitable for reliable biometric
comparison. Does NOT determine identity or liveness, and avoids arbitrary
single-number weighted scores.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from ai.detection.face_detector import DetectionResult, validate_bgr_image


@dataclass(frozen=True)
class QualityMetric:
    """Individual quality check result."""

    name: str
    value: Optional[float]
    status: str  # "PASS" | "WARNING" | "FAIL" | "NOT_MEASURABLE"
    measurable: bool
    explanation: str


@dataclass(frozen=True)
class QualityResult:
    """Structured quality assessment outcome (no arbitrary weighted score)."""

    decision: str  # "ACCEPTABLE" | "RETAKE_REQUIRED" | "REVIEW"
    metrics: dict[str, QualityMetric]
    reasons: list[str]
    latency_ms: float


def _unmeasurable(name: str, reason: str) -> QualityMetric:
    return QualityMetric(
        name=name,
        value=None,
        status="NOT_MEASURABLE",
        measurable=False,
        explanation=reason,
    )


class QualityAssessor:
    """Rule-based CPU face image quality assessor."""

    def __init__(
        self,
        min_bbox_px_fail: float = 60.0,
        min_bbox_px_warn: float = 90.0,
        min_area_ratio_fail: float = 0.02,
        min_area_ratio_warn: float = 0.04,
        max_area_ratio_warn: float = 0.70,
        max_area_ratio_fail: float = 0.85,
        min_laplacian_var_fail: float = 25.0,
        min_laplacian_var_warn: float = 60.0,
        min_brightness_fail: float = 40.0,
        min_brightness_warn: float = 65.0,
        max_brightness_warn: float = 205.0,
        max_brightness_fail: float = 225.0,
        max_roll_deg_warn: float = 15.0,
        max_roll_deg_fail: float = 25.0,
        max_yaw_proxy_warn: float = 0.35,
        max_yaw_proxy_fail: float = 0.55,
    ) -> None:
        self.min_bbox_px_fail = min_bbox_px_fail
        self.min_bbox_px_warn = min_bbox_px_warn
        self.min_area_ratio_fail = min_area_ratio_fail
        self.min_area_ratio_warn = min_area_ratio_warn
        self.max_area_ratio_warn = max_area_ratio_warn
        self.max_area_ratio_fail = max_area_ratio_fail
        self.min_laplacian_var_fail = min_laplacian_var_fail
        self.min_laplacian_var_warn = min_laplacian_var_warn
        self.min_brightness_fail = min_brightness_fail
        self.min_brightness_warn = min_brightness_warn
        self.max_brightness_warn = max_brightness_warn
        self.max_brightness_fail = max_brightness_fail
        self.max_roll_deg_warn = max_roll_deg_warn
        self.max_roll_deg_fail = max_roll_deg_fail
        self.max_yaw_proxy_warn = max_yaw_proxy_warn
        self.max_yaw_proxy_fail = max_yaw_proxy_fail

    def assess(self, image: np.ndarray, detection: DetectionResult) -> QualityResult:
        """Assess image & detected face suitability for biometric comparison."""
        t0 = time.perf_counter()

        img_err = validate_bgr_image(image)
        if img_err is not None:
            metrics = {
                name: _unmeasurable(name, f"Invalid image: {img_err}")
                for name in (
                    "bbox_dimensions",
                    "relative_face_size",
                    "sharpness_laplacian",
                    "illumination_brightness",
                    "pose_roll_deg",
                    "pose_yaw_proxy",
                    "face_visibility_boundary",
                )
            }
            return QualityResult(
                decision="RETAKE_REQUIRED",
                metrics=metrics,
                reasons=[f"INVALID_IMAGE: {img_err}"],
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        if detection.status != "OK" or detection.selected_face is None:
            reason_code = detection.status
            metrics = {
                name: _unmeasurable(name, f"Detection did not yield a single face ({reason_code}).")
                for name in (
                    "bbox_dimensions",
                    "relative_face_size",
                    "sharpness_laplacian",
                    "illumination_brightness",
                    "pose_roll_deg",
                    "pose_yaw_proxy",
                    "face_visibility_boundary",
                )
            }
            return QualityResult(
                decision="RETAKE_REQUIRED",
                metrics=metrics,
                reasons=[f"{reason_code}: {detection.error or 'Single face required.'}"],
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        img_h, img_w = image.shape[:2]
        face = detection.selected_face
        x, y, w, h = face.bbox
        metrics: dict[str, QualityMetric] = {}

        # 1. Bounding-box dimensions
        min_dim = float(min(w, h))
        if min_dim < self.min_bbox_px_fail:
            bbox_status = "FAIL"
            bbox_msg = f"Face bbox min dimension {min_dim:.1f}px < {self.min_bbox_px_fail:.0f}px."
        elif min_dim < self.min_bbox_px_warn:
            bbox_status = "WARNING"
            bbox_msg = f"Face bbox min dimension {min_dim:.1f}px < {self.min_bbox_px_warn:.0f}px."
        else:
            bbox_status = "PASS"
            bbox_msg = f"Face bbox min dimension {min_dim:.1f}px is sufficient."
        metrics["bbox_dimensions"] = QualityMetric("bbox_dimensions", round(min_dim, 2), bbox_status, True, bbox_msg)

        # 2. Face size relative to image dimensions
        area_ratio = float((max(0.0, w) * max(0.0, h)) / float(img_w * img_h))
        if area_ratio < self.min_area_ratio_fail:
            rel_status = "FAIL"
            rel_msg = f"Face area ratio {area_ratio:.4f} < {self.min_area_ratio_fail:.2f} (too small)."
        elif area_ratio > self.max_area_ratio_fail:
            rel_status = "FAIL"
            rel_msg = f"Face area ratio {area_ratio:.4f} > {self.max_area_ratio_fail:.2f} (too close)."
        elif area_ratio < self.min_area_ratio_warn or area_ratio > self.max_area_ratio_warn:
            rel_status = "WARNING"
            rel_msg = f"Face area ratio {area_ratio:.4f} is outside ideal range [{self.min_area_ratio_warn:.2f}, {self.max_area_ratio_warn:.2f}]."
        else:
            rel_status = "PASS"
            rel_msg = f"Face area ratio {area_ratio:.4f} is within normal range."
        metrics["relative_face_size"] = QualityMetric("relative_face_size", round(area_ratio, 4), rel_status, True, rel_msg)

        # 3 & 4. Clipped ROI for sharpness & brightness
        x1 = max(0, int(math.floor(x)))
        y1 = max(0, int(math.floor(y)))
        x2 = min(img_w, int(math.ceil(x + w)))
        y2 = min(img_h, int(math.ceil(y + h)))

        if x2 <= x1 + 4 or y2 <= y1 + 4:
            metrics["sharpness_laplacian"] = _unmeasurable("sharpness_laplacian", "Face ROI too small/out-of-bounds to measure sharpness.")
            metrics["illumination_brightness"] = _unmeasurable("illumination_brightness", "Face ROI too small/out-of-bounds to measure brightness.")
        else:
            roi = image[y1:y2, x1:x2]
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            canon = cv2.resize(gray, (112, 112), interpolation=cv2.INTER_AREA)

            lap_var = float(cv2.Laplacian(canon, cv2.CV_64F).var())
            if lap_var < self.min_laplacian_var_fail:
                sharp_status = "FAIL"
                sharp_msg = f"Laplacian variance {lap_var:.2f} < {self.min_laplacian_var_fail:.1f} (blurry)."
            elif lap_var < self.min_laplacian_var_warn:
                sharp_status = "WARNING"
                sharp_msg = f"Laplacian variance {lap_var:.2f} < {self.min_laplacian_var_warn:.1f} (soft focus)."
            else:
                sharp_status = "PASS"
                sharp_msg = f"Laplacian variance {lap_var:.2f} indicates acceptable sharpness."
            metrics["sharpness_laplacian"] = QualityMetric("sharpness_laplacian", round(lap_var, 2), sharp_status, True, sharp_msg)

            mean_luma = float(np.mean(gray))
            if mean_luma < self.min_brightness_fail:
                bright_status = "FAIL"
                bright_msg = f"Mean luminance {mean_luma:.1f} < {self.min_brightness_fail:.0f} (too dark)."
            elif mean_luma > self.max_brightness_fail:
                bright_status = "FAIL"
                bright_msg = f"Mean luminance {mean_luma:.1f} > {self.max_brightness_fail:.0f} (overexposed)."
            elif mean_luma < self.min_brightness_warn or mean_luma > self.max_brightness_warn:
                bright_status = "WARNING"
                bright_msg = f"Mean luminance {mean_luma:.1f} is outside ideal range [{self.min_brightness_warn:.0f}, {self.max_brightness_warn:.0f}]."
            else:
                bright_status = "PASS"
                bright_msg = f"Mean luminance {mean_luma:.1f} is well-exposed."
            metrics["illumination_brightness"] = QualityMetric("illumination_brightness", round(mean_luma, 2), bright_status, True, bright_msg)

        # 5. Pose / rotation from YuNet 5-pt landmarks: [right_eye, left_eye, nose, r_mouth, l_mouth]
        lm = face.landmarks_5pt
        re_x, re_y = float(lm[0, 0]), float(lm[0, 1])
        le_x, le_y = float(lm[1, 0]), float(lm[1, 1])
        nose_x = float(lm[2, 0])
        dx = le_x - re_x
        dy = le_y - re_y
        iod = math.hypot(dx, dy)

        if iod < 5.0:
            metrics["pose_roll_deg"] = _unmeasurable("pose_roll_deg", "Inter-ocular distance < 5px; roll unreliable.")
            metrics["pose_yaw_proxy"] = _unmeasurable("pose_yaw_proxy", "Inter-ocular distance < 5px; yaw proxy unreliable.")
        else:
            roll_deg = abs(math.degrees(math.atan2(dy, dx)))
            if roll_deg > self.max_roll_deg_fail:
                roll_status = "FAIL"
                roll_msg = f"In-plane roll {roll_deg:.1f} deg > {self.max_roll_deg_fail:.0f} deg."
            elif roll_deg > self.max_roll_deg_warn:
                roll_status = "WARNING"
                roll_msg = f"In-plane roll {roll_deg:.1f} deg > {self.max_roll_deg_warn:.0f} deg."
            else:
                roll_status = "PASS"
                roll_msg = f"In-plane roll {roll_deg:.1f} deg is acceptable."
            metrics["pose_roll_deg"] = QualityMetric("pose_roll_deg", round(roll_deg, 2), roll_status, True, roll_msg)

            eye_mid_x = 0.5 * (re_x + le_x)
            yaw_proxy = abs(nose_x - eye_mid_x) / iod
            if yaw_proxy > self.max_yaw_proxy_fail:
                yaw_status = "FAIL"
                yaw_msg = f"Yaw asymmetry proxy {yaw_proxy:.2f} > {self.max_yaw_proxy_fail:.2f} (excessive turn)."
            elif yaw_proxy > self.max_yaw_proxy_warn:
                yaw_status = "WARNING"
                yaw_msg = f"Yaw asymmetry proxy {yaw_proxy:.2f} > {self.max_yaw_proxy_warn:.2f} (moderate turn)."
            else:
                yaw_status = "PASS"
                yaw_msg = f"Yaw asymmetry proxy {yaw_proxy:.2f} is near-frontal."
            metrics["pose_yaw_proxy"] = QualityMetric("pose_yaw_proxy", round(yaw_proxy, 3), yaw_status, True, yaw_msg)

        # 6. Face visibility / boundary clipping (not semantic occlusion)
        bbox_area = max(1e-6, w * h)
        in_w = max(0.0, min(x + w, float(img_w)) - max(x, 0.0))
        in_h = max(0.0, min(y + h, float(img_h)) - max(y, 0.0))
        visible_ratio = float((in_w * in_h) / bbox_area)
        lm_in_bounds = bool(
            np.all(lm[:, 0] >= 0.0)
            and np.all(lm[:, 0] < float(img_w))
            and np.all(lm[:, 1] >= 0.0)
            and np.all(lm[:, 1] < float(img_h))
        )
        if not lm_in_bounds or visible_ratio < 0.85:
            vis_status = "FAIL"
            vis_msg = f"Face clipped at border (visible_ratio={visible_ratio:.2f}, landmarks_in_bounds={lm_in_bounds})."
        elif visible_ratio < 0.99:
            vis_status = "WARNING"
            vis_msg = f"Face bbox slightly touches border (visible_ratio={visible_ratio:.2f})."
        else:
            vis_status = "PASS"
            vis_msg = "Face bbox and 5 landmarks are fully inside image bounds."
        metrics["face_visibility_boundary"] = QualityMetric("face_visibility_boundary", round(visible_ratio, 3), vis_status, True, vis_msg)

        # Decision aggregation (rule-based, no arbitrary weighted score)
        fail_reasons = [f"{m.name}: {m.explanation}" for m in metrics.values() if m.status == "FAIL"]
        warn_reasons = [
            f"{m.name}: {m.explanation}"
            for m in metrics.values()
            if m.status in ("WARNING", "NOT_MEASURABLE")
        ]

        if fail_reasons:
            decision = "RETAKE_REQUIRED"
            reasons = fail_reasons + warn_reasons
        elif warn_reasons:
            decision = "REVIEW"
            reasons = warn_reasons
        else:
            decision = "ACCEPTABLE"
            reasons = []

        return QualityResult(
            decision=decision,
            metrics=metrics,
            reasons=reasons,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
        )
