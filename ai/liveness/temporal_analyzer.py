"""CPU-first temporal facial evidence extraction from short selfie videos.

Extracts per-frame YuNet detections, QualityAssessor results, face-presence
consistency, and observable 2D bbox/landmark geometry changes.
Does NOT claim presentation attack detection (PAD), 3D head-pose estimation,
or verified liveness (`LIVE`/`SPOOF`).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

import numpy as np

from ai.detection.face_detector import FaceDetector, ResizeMode
from ai.liveness.video_decoder import (
    VideoMetadata,
    VideoSamplingConfig,
    VideoStreamSummary,
    iter_sampled_video_frames,
)
from ai.quality.quality_assessor import QualityAssessor

EvidenceStatus = Literal["PASS", "FAIL", "INSUFFICIENT_EVIDENCE", "NOT_MEASURABLE", "PROCESSING_ERROR", "TURN_PENDING"]


@dataclass(frozen=True)
class TemporalAnalysisConfig:
    """Thresholds for observable temporal facial evidence checks (not PAD)."""

    min_sampled_frames: int = 3
    min_usable_frames: int = 2
    min_face_presence_ratio: float = 0.75
    min_norm_center_shift: float = 0.02   # Minimum 2D shift (relative to face width) to rule out frozen/jitter-only sequence
    min_landmark_jitter: float = 0.015    # Minimum 2D landmark ratio std to rule out static image


@dataclass(frozen=True)
class FrameTemporalEvidence:
    """Per-frame detection and quality evidence with timestamp."""

    frame_index: int
    timestamp_ms: float
    timestamp_source: Literal["decoder", "estimated"]
    detection_status: str
    face_count: int
    detection_confidence: Optional[float]
    bbox: Optional[tuple[float, float, float, float]]
    landmarks_5pt: Optional[list[list[float]]]
    quality_decision: Optional[str]
    quality_reasons: list[str]
    usable: bool


@dataclass(frozen=True)
class ObservableTemporalMetrics:
    """Observable 2D face-presence and geometry variation metrics across usable frames."""

    face_presence_ratio: float
    usable_frame_ratio: float
    multiple_face_frames: int
    no_face_frames: int
    bbox_center_displacement_px: Optional[float]
    bbox_center_norm_shift: Optional[float]
    bbox_scale_change_ratio: Optional[float]
    interocular_distance_std_px: Optional[float]
    nose_offset_norm_std: Optional[float]


@dataclass(frozen=True)
class TemporalLatencyBreakdown:
    """Per-stage CPU latency in milliseconds."""

    decode_ms: float
    sampling_ms: float
    detection_ms: float
    quality_ms: float
    temporal_analysis_ms: float
    total_ms: float


@dataclass(frozen=True)
class TemporalEvidenceResult:
    """Structured temporal facial evidence outcome (never LIVE/SPOOF)."""

    overall_status: EvidenceStatus
    presence_consistency_status: EvidenceStatus
    quality_consistency_status: EvidenceStatus
    temporal_variation_status: EvidenceStatus
    reason_codes: list[str]
    metadata: Optional[VideoMetadata]
    sampling_config: VideoSamplingConfig
    decoded_frames: int
    sampled_frames: int
    usable_frames: int
    frame_evidence: list[FrameTemporalEvidence]
    temporal_metrics: Optional[ObservableTemporalMetrics]
    latency: TemporalLatencyBreakdown
    error: Optional[str] = None


def analyze_video_temporal_evidence(
    video_path: str | Path,
    detector: FaceDetector,
    quality_assessor: Optional[QualityAssessor] = None,
    sampling_config: VideoSamplingConfig = VideoSamplingConfig(),
    analysis_config: TemporalAnalysisConfig = TemporalAnalysisConfig(),
    target_size: Optional[tuple[int, int]] = (640, 640),
    resize_mode: ResizeMode = "aspect_dynamic",
) -> TemporalEvidenceResult:
    """Stream-decode a video and analyze temporal facial evidence on CPU."""
    t_total_start = time.perf_counter()
    assessor = quality_assessor or QualityAssessor()
    stream_info: dict[str, object] = {}

    frame_evidence: list[FrameTemporalEvidence] = []
    turn_detected: bool = False
    det_ms_acc = 0.0
    qual_ms_acc = 0.0

    for sampled in iter_sampled_video_frames(video_path, config=sampling_config, summary_out=stream_info):
        # Detect frame
        t_det = time.perf_counter()
        det = detector.detect(sampled.image, target_size=target_size, resize_mode=resize_mode)
        # Mark if an unexpected turn was seen – pipeline will wait for user re‑orientation later.
        if det.status == "UNEXPECTED_TURN":
            turn_detected = True
        det_ms_acc += (time.perf_counter() - t_det) * 1000.0

        t_qual = time.perf_counter()
        qual = assessor.assess(sampled.image, det)
        qual_ms_acc += (time.perf_counter() - t_qual) * 1000.0

        sel = det.selected_face
        # Allow a pending turn status – we treat it as usable later after the user re‑orients.
        usable = (det.status == "OK" or det.status == "UNEXPECTED_TURN") and sel is not None and qual.decision != "RETAKE_REQUIRED"
        frame_evidence.append(
            FrameTemporalEvidence(
                frame_index=sampled.frame_index,
                timestamp_ms=sampled.timestamp_ms,
                timestamp_source=sampled.timestamp_source,
                detection_status=det.status,
                face_count=det.face_count,
                detection_confidence=round(float(sel.score), 4) if sel is not None else None,
                bbox=sel.bbox if sel is not None else None,
                landmarks_5pt=[[round(float(v), 2) for v in pt] for pt in sel.landmarks_5pt] if sel is not None else None,
                quality_decision=qual.decision,
                quality_reasons=list(qual.reasons),
                usable=usable,
            )
        )
        # Detect unexpected‑turn frames – they are not failures but require user re‑orientation.
        if det.status == "UNEXPECTED_TURN":
            turn_detected = True
        t_det = time.perf_counter()
        det = detector.detect(sampled.image, target_size=target_size, resize_mode=resize_mode)
        if det.status == "UNEXPECTED_TURN":
            turn_detected = True
        det_ms_acc += (time.perf_counter() - t_det) * 1000.0

        t_qual = time.perf_counter()
        qual = assessor.assess(sampled.image, det)
        qual_ms_acc += (time.perf_counter() - t_qual) * 1000.0

        sel = det.selected_face
        # Allow a pending turn status – we treat it as usable later after the user re‑orients.
    usable = (det.status == "OK" or det.status == "UNEXPECTED_TURN") and sel is not None and qual.decision != "RETAKE_REQUIRED"
        frame_evidence.append(
            FrameTemporalEvidence(
                frame_index=sampled.frame_index,
                timestamp_ms=sampled.timestamp_ms,
                timestamp_source=sampled.timestamp_source,
                detection_status=det.status,
                face_count=det.face_count,
                detection_confidence=round(float(sel.score), 4) if sel is not None else None,
                bbox=sel.bbox if sel is not None else None,
                landmarks_5pt=[[round(float(v), 2) for v in pt] for pt in sel.landmarks_5pt] if sel is not None else None,
                quality_decision=qual.decision,
                quality_reasons=list(qual.reasons),
                usable=usable,
            )
        )

    summary = stream_info.get("summary")
    assert isinstance(summary, VideoStreamSummary)

    t_temp_start = time.perf_counter()

    # Handle stream-level decode/validation errors first
    if summary.status != "OK":
        overall: EvidenceStatus = "PROCESSING_ERROR" if summary.status == "PROCESSING_ERROR" else "INSUFFICIENT_EVIDENCE"
        temp_ms = (time.perf_counter() - t_temp_start) * 1000.0
        total_ms = (time.perf_counter() - t_total_start) * 1000.0
        return TemporalEvidenceResult(
            overall_status=overall,
            presence_consistency_status="NOT_MEASURABLE",
            quality_consistency_status="NOT_MEASURABLE",
            temporal_variation_status="NOT_MEASURABLE",
            reason_codes=[summary.reason_code],
            metadata=summary.metadata,
            sampling_config=sampling_config,
            decoded_frames=summary.decoded_frames,
            sampled_frames=summary.sampled_frames,
            usable_frames=sum(1 for f in frame_evidence if f.usable),
            frame_evidence=frame_evidence,
            temporal_metrics=None,
            latency=TemporalLatencyBreakdown(
                decode_ms=summary.decode_latency_ms,
                sampling_ms=summary.sampling_latency_ms,
                detection_ms=round(det_ms_acc, 3),
                quality_ms=round(qual_ms_acc, 3),
                temporal_analysis_ms=round(temp_ms, 3),
                total_ms=round(total_ms, 3),
            ),
            error=summary.error,
        )

    total_sampled = len(frame_evidence)
    single_face_frames = [f for f in frame_evidence if f.detection_status == "OK"]
    usable_list = [f for f in frame_evidence if f.usable]
    multi_face_count = sum(1 for f in frame_evidence if f.detection_status == "MULTIPLE_FACES")
    no_face_count = sum(1 for f in frame_evidence if f.detection_status == "NO_FACE")
    det_error_count = sum(1 for f in frame_evidence if f.detection_status in ("ERROR", "INVALID_IMAGE"))

    presence_ratio = (len(single_face_frames) / float(total_sampled)) if total_sampled > 0 else 0.0
    usable_ratio = (len(usable_list) / float(total_sampled)) if total_sampled > 0 else 0.0

    reason_codes: list[str] = []

    if total_sampled < analysis_config.min_sampled_frames:
        reason_codes.append("INSUFFICIENT_SAMPLED_FRAMES")
    if det_error_count > 0:
        reason_codes.append("DETECTOR_ERROR")
    if multi_face_count > 0:
        reason_codes.append("MULTIPLE_FACES_DETECTED")
    if len(single_face_frames) == 0 and total_sampled > 0:
        reason_codes.append("NO_FACE_DETECTED")

    # Presence consistency status
    if total_sampled == 0 or det_error_count == total_sampled:
        presence_status: EvidenceStatus = "PROCESSING_ERROR" if det_error_count > 0 else "INSUFFICIENT_EVIDENCE"
    elif multi_face_count > 0 or len(single_face_frames) == 0:
        presence_status = "FAIL"
    elif total_sampled < analysis_config.min_sampled_frames or presence_ratio < analysis_config.min_face_presence_ratio:
        presence_status = "INSUFFICIENT_EVIDENCE"
        if "INCONSISTENT_FACE_PRESENCE" not in reason_codes:
            reason_codes.append("INCONSISTENT_FACE_PRESENCE")
    else:
        presence_status = "PASS"

    # Quality consistency status
    if len(single_face_frames) == 0:
        quality_status: EvidenceStatus = "NOT_MEASURABLE"
    elif len(usable_list) < analysis_config.min_usable_frames:
        quality_status = "FAIL"
        reason_codes.append("QUALITY_CHECK_FAILED")
    else:
        quality_status = "PASS"

    # Observable 2D temporal variation across usable frames
    center_disp_px: Optional[float] = None
    center_norm_shift: Optional[float] = None
    scale_change_ratio: Optional[float] = None
    interocular_std_px: Optional[float] = None
    nose_offset_norm_std: Optional[float] = None

    if len(usable_list) >= 2:
        centers = []
        widths = []
        interocular_dists = []
        nose_ratios = []

        for f in usable_list:
            assert f.bbox is not None and f.landmarks_5pt is not None
            x, y, w, h = f.bbox
            centers.append((x + 0.5 * w, y + 0.5 * h))
            widths.append(max(w, 1.0))

            pts = np.asarray(f.landmarks_5pt, dtype=np.float64)
            # YuNet 5-pt: 0=right_eye, 1=left_eye, 2=nose
            iod = float(np.linalg.norm(pts[1] - pts[0]))
            interocular_dists.append(iod)
            eye_mid_x = 0.5 * (pts[0, 0] + pts[1, 0])
            nose_ratios.append((pts[2, 0] - eye_mid_x) / max(iod, 1.0))

        c_arr = np.asarray(centers, dtype=np.float64)
        step_dists = np.linalg.norm(np.diff(c_arr, axis=0), axis=1)
        center_disp_px = round(float(np.sum(step_dists)), 3)
        mean_w = float(np.mean(widths))
        center_norm_shift = round(float(np.max(step_dists) / max(mean_w, 1.0)), 5)
        scale_change_ratio = round(float((max(widths) - min(widths)) / max(mean_w, 1.0)), 5)
        interocular_std_px = round(float(np.std(interocular_dists)), 4)
        nose_offset_norm_std = round(float(np.std(nose_ratios)), 5)

        is_static = (
            center_norm_shift < analysis_config.min_norm_center_shift
            and nose_offset_norm_std < analysis_config.min_landmark_jitter
        )
        if is_static:
            temporal_status: EvidenceStatus = "FAIL"
            reason_codes.append("STATIC_FRAME_SEQUENCE")
        else:
            temporal_status = "PASS"
    else:
        temporal_status = "NOT_MEASURABLE"
        if len(single_face_frames) > 0:
            reason_codes.append("INSUFFICIENT_USABLE_FRAMES")

    metrics = ObservableTemporalMetrics(
        face_presence_ratio=round(presence_ratio, 4),
        usable_frame_ratio=round(usable_ratio, 4),
        multiple_face_frames=multi_face_count,
        no_face_frames=no_face_count,
        bbox_center_displacement_px=center_disp_px,
        bbox_center_norm_shift=center_norm_shift,
        bbox_scale_change_ratio=scale_change_ratio,
        interocular_distance_std_px=interocular_std_px,
        nose_offset_norm_std=nose_offset_norm_std,
    )

    # Overall evidence status (never LIVE / SPOOF)
    if det_error_count == total_sampled and total_sampled > 0:
        overall_status: EvidenceStatus = "PROCESSING_ERROR"
    elif presence_status == "FAIL" or quality_status == "FAIL" or temporal_status == "FAIL":
        overall_status = "FAIL"
    elif presence_status == "INSUFFICIENT_EVIDENCE" or temporal_status == "NOT_MEASURABLE" or det_error_count > 0:
        overall_status = "INSUFFICIENT_EVIDENCE"
    else:
        overall_status = "PASS"
        reason_codes.append("TEMPORAL_EVIDENCE_COLLECTED")

    temp_ms = (time.perf_counter() - t_temp_start) * 1000.0
    total_ms = (time.perf_counter() - t_total_start) * 1000.0

    return TemporalEvidenceResult(
        overall_status=overall_status,
        presence_consistency_status=presence_status,
        quality_consistency_status=quality_status,
        temporal_variation_status=temporal_status,
        reason_codes=reason_codes,
        metadata=summary.metadata,
        sampling_config=sampling_config,
        decoded_frames=summary.decoded_frames,
        sampled_frames=summary.sampled_frames,
        usable_frames=len(usable_list),
        frame_evidence=frame_evidence,
        temporal_metrics=metrics,
        latency=TemporalLatencyBreakdown(
            decode_ms=summary.decode_latency_ms,
            sampling_ms=summary.sampling_latency_ms,
            detection_ms=round(det_ms_acc, 3),
            quality_ms=round(qual_ms_acc, 3),
            temporal_analysis_ms=round(temp_ms, 3),
            total_ms=round(total_ms, 3),
        ),
        error=None,
    )
