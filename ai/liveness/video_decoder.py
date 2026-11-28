"""Memory-safe CPU video decoding, validation, and timestamped frame sampling."""

from __future__ import annotations

import math
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

import cv2
import numpy as np

from ai.detection.face_detector import validate_bgr_image

SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}


@dataclass(frozen=True)
class VideoSamplingConfig:
    """Configuration for streaming video validation and frame sampling."""

    sample_interval_seconds: float = 0.5
    max_sampled_frames: int = 10
    min_duration_seconds: float = 1.0
    max_duration_seconds: float = 30.0
    min_width: int = 160
    min_height: int = 160
    max_failed_frame_ratio: float = 0.25
    # Mobile encoders emit a few repeated/zero timestamps (edit lists, B-frames, VFR, EOF). The
    # duration is measured between decoder timestamps only, and only if at least this share of
    # the sampled frames carry a usable (strictly increasing) decoder timestamp (KI-11).
    min_decoder_timestamp_ratio: float = 0.8
    # Resource caps (KI-14 / KI-18): reject oversized frames before decoding, and stop runaway
    # streams whose container metadata lies about their length.
    max_frame_pixels: int = 3840 * 2160
    max_grabbed_frames: int = 7200
    max_decode_seconds: float = 20.0


@dataclass(frozen=True)
class VideoMetadata:
    """Validated metadata extracted from a video container."""

    path: str
    extension: str
    fps: float
    reported_frame_count: int
    width: int
    height: int
    estimated_duration_seconds: float


@dataclass(frozen=True)
class SampledVideoFrame:
    """Single decoded and validated BGR frame with original index and timestamp."""

    frame_index: int
    timestamp_ms: float
    image: np.ndarray
    timestamp_source: Literal["decoder", "estimated"] = "decoder"


@dataclass(frozen=True)
class VideoStreamSummary:
    """Summary of streaming decode & sampling execution."""

    status: str  # "OK" | "INSUFFICIENT_EVIDENCE" | "PROCESSING_ERROR"
    reason_code: str
    metadata: Optional[VideoMetadata]
    decoded_frames: int
    sampled_frames: int
    failed_frames: int
    decode_latency_ms: float
    sampling_latency_ms: float
    reliable_duration_seconds: Optional[float] = None
    estimated_duration_seconds: Optional[float] = None
    error: Optional[str] = None
    decoder_timestamp_count: int = 0
    estimated_timestamp_count: int = 0


def validate_video_file(
    video_path: str | Path,
    config: VideoSamplingConfig = VideoSamplingConfig(),
) -> tuple[Optional[VideoMetadata], Optional[str], Optional[str]]:
    """Validate file existence, extension, container readability, dimensions, and duration.

    Returns (metadata, status_on_error, reason_code_on_error).
    """
    path = Path(video_path)
    if not path.is_file():
        return None, "PROCESSING_ERROR", f"FILE_NOT_FOUND: Video file does not exist: {path.name}"

    ext = path.suffix.lower()
    if ext not in SUPPORTED_VIDEO_EXTENSIONS:
        return None, "PROCESSING_ERROR", f"UNSUPPORTED_FORMAT: Unsupported video extension '{ext}'"

    if path.stat().st_size <= 0:
        return None, "PROCESSING_ERROR", "CORRUPTED_VIDEO: Video file is empty"

    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            return None, "PROCESSING_ERROR", "CORRUPTED_VIDEO: Failed to open video container"

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

        if not math.isfinite(fps) or fps <= 0.0:
            return None, "PROCESSING_ERROR", "CORRUPTED_VIDEO: Invalid or missing video FPS"

        if width * height > config.max_frame_pixels:
            return (
                None,
                "PROCESSING_ERROR",
                f"VIDEO_TOO_LARGE: Frame dimensions {width}x{height} exceed {config.max_frame_pixels} pixels",
            )

        if width < config.min_width or height < config.min_height:
            return (
                None,
                "INSUFFICIENT_EVIDENCE",
                f"INVALID_DIMENSIONS: Frame dimensions {width}x{height} below minimum {config.min_width}x{config.min_height}",
            )

        # Some VFR/WebM containers report frame_count <= 0; allow streaming and verify actual duration at EOF.
        duration_s = (frame_count / fps) if frame_count > 0 else 0.0
        if frame_count > 0 and duration_s < config.min_duration_seconds:
            return (
                None,
                "INSUFFICIENT_EVIDENCE",
                f"VIDEO_TOO_SHORT: Duration {duration_s:.2f}s < minimum {config.min_duration_seconds:.2f}s",
            )
        if frame_count > 0 and duration_s > config.max_duration_seconds:
            return (
                None,
                "INSUFFICIENT_EVIDENCE",
                f"VIDEO_TOO_LONG: Duration {duration_s:.2f}s > maximum {config.max_duration_seconds:.2f}s",
            )

        return (
            VideoMetadata(
                path=str(path),
                extension=ext,
                fps=fps,
                reported_frame_count=frame_count,
                width=width,
                height=height,
                estimated_duration_seconds=round(duration_s, 4),
            ),
            None,
            None,
        )
    finally:
        cap.release()


def iter_sampled_video_frames(
    video_path: str | Path,
    config: VideoSamplingConfig = VideoSamplingConfig(),
    summary_out: Optional[dict[str, object]] = None,
) -> Iterator[SampledVideoFrame]:
    """Stream-decode and yield sampled frames one at a time without loading the full video.

    Uses `cap.grab()` for skipped frames and `cap.retrieve()` only for sampled indices.
    Populates `summary_out` (if provided) when iteration finishes or aborts.
    """
    if config.sample_interval_seconds <= 0.0:
        raise ValueError("sample_interval_seconds must be positive")
    if config.max_sampled_frames <= 0:
        raise ValueError("max_sampled_frames must be positive")
    if not (0.0 < config.min_decoder_timestamp_ratio <= 1.0):
        raise ValueError("min_decoder_timestamp_ratio must be in (0, 1]")

    t_start = time.perf_counter()
    metadata, err_status, err_reason = validate_video_file(video_path, config=config)
    if metadata is None or err_status is not None:
        if summary_out is not None:
            summary_out["summary"] = VideoStreamSummary(
                status=err_status or "PROCESSING_ERROR",
                reason_code=(err_reason or "CORRUPTED_VIDEO").split(":", 1)[0],
                metadata=None,
                decoded_frames=0,
                sampled_frames=0,
                failed_frames=0,
                decode_latency_ms=round((time.perf_counter() - t_start) * 1000.0, 3),
                sampling_latency_ms=0.0,
                error=err_reason,
            )
        return

    step_frames = max(1, int(round(metadata.fps * config.sample_interval_seconds)))
    decoded_frames = 0
    sampled_frames = 0
    failed_frames = 0
    decode_ms_acc = (time.perf_counter() - t_start) * 1000.0
    sample_ms_acc = 0.0
    abort_reason: Optional[str] = None
    abort_status: Optional[str] = None
    last_ts_ms: float = -1.0
    first_decoder_ts_ms: Optional[float] = None
    last_decoder_ts_ms: Optional[float] = None
    last_decoder_idx = -1
    decoder_timestamp_count = 0
    estimated_timestamp_count = 0
    last_seen_frame_idx = -1
    reliable_duration_s: Optional[float] = None
    estimated_duration_s: Optional[float] = None

    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            if summary_out is not None:
                summary_out["summary"] = VideoStreamSummary(
                    status="PROCESSING_ERROR",
                    reason_code="CORRUPTED_VIDEO",
                    metadata=metadata,
                    decoded_frames=0,
                    sampled_frames=0,
                    failed_frames=0,
                    decode_latency_ms=round((time.perf_counter() - t_start) * 1000.0, 3),
                    sampling_latency_ms=0.0,
                    error="Failed to reopen video container for streaming",
                )
            return

        frame_idx = 0
        while sampled_frames < config.max_sampled_frames:
            if frame_idx >= config.max_grabbed_frames:
                abort_status = "PROCESSING_ERROR"
                abort_reason = f"DECODE_BUDGET_EXCEEDED: more than {config.max_grabbed_frames} frames grabbed"
                break
            t_grab = time.perf_counter()
            grabbed = cap.grab()
            t_after_grab = time.perf_counter()
            decode_ms_acc += (t_after_grab - t_grab) * 1000.0
            if (t_after_grab - t_start) > config.max_decode_seconds:
                abort_status = "PROCESSING_ERROR"
                abort_reason = f"DECODE_BUDGET_EXCEEDED: decoding exceeded {config.max_decode_seconds:.1f}s"
                break

            if not grabbed:
                if frame_idx == 0:
                    abort_status = "PROCESSING_ERROR"
                    abort_reason = "CORRUPTED_VIDEO: Unable to grab first frame"
                break

            last_seen_frame_idx = frame_idx
            if frame_idx % step_frames == 0:
                t_ret = time.perf_counter()
                ok, frame = cap.retrieve()
                t_after_ret = time.perf_counter()
                decode_ms_acc += (t_after_ret - t_ret) * 1000.0

                img_err = validate_bgr_image(frame) if ok else "cap.retrieve() returned False"
                if img_err is not None:
                    failed_frames += 1
                else:
                    decoded_frames += 1
                    sampled_frames += 1
                    raw_pos = float(cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0)
                    # A decoder timestamp is usable when it advances the *decoder* clock. Comparing
                    # against estimated timestamps (as before) let one estimate run ahead of a
                    # restarted phone clock and turned every later frame into an estimate (KI-11).
                    decoder_ok = math.isfinite(raw_pos) and raw_pos >= 0.0 and (
                        (last_decoder_ts_ms is None and (raw_pos > 0.0 or frame_idx == 0))
                        or (last_decoder_ts_ms is not None and raw_pos > last_decoder_ts_ms)
                    )
                    if decoder_ok:
                        ts_source: Literal["decoder", "estimated"] = "decoder"
                        decoder_timestamp_count += 1
                        if first_decoder_ts_ms is None:
                            first_decoder_ts_ms = raw_pos
                        last_decoder_ts_ms = raw_pos
                        last_decoder_idx = frame_idx
                        candidate_ts = raw_pos
                    else:
                        ts_source = "estimated"
                        estimated_timestamp_count += 1
                        if last_decoder_ts_ms is not None:
                            candidate_ts = last_decoder_ts_ms + (frame_idx - last_decoder_idx) * 1000.0 / metadata.fps
                        else:
                            candidate_ts = (frame_idx / metadata.fps) * 1000.0
                    # Yielded timestamps stay strictly increasing for downstream temporal checks.
                    ts_ms = max(candidate_ts, last_ts_ms + 0.001) if last_ts_ms >= 0.0 else candidate_ts
                    last_ts_ms = ts_ms
                    if (
                        first_decoder_ts_ms is not None
                        and last_decoder_ts_ms is not None
                        and (last_decoder_ts_ms - first_decoder_ts_ms) / 1000.0 > config.max_duration_seconds
                    ):
                        abort_status = "INSUFFICIENT_EVIDENCE"
                        abort_reason = (
                            f"VIDEO_TOO_LONG: Decoder timestamps exceed maximum {config.max_duration_seconds:.2f}s"
                        )
                        break
                    sample_ms_acc += (time.perf_counter() - t_after_ret) * 1000.0
                    yield SampledVideoFrame(
                        frame_index=frame_idx,
                        timestamp_ms=round(ts_ms, 3),
                        image=frame,
                        timestamp_source=ts_source,
                    )

            frame_idx += 1

        total_attempted = decoded_frames + failed_frames
        if last_seen_frame_idx >= 0:
            estimated_duration_s = round(
                max(
                    (last_seen_frame_idx + 1) / metadata.fps,
                    (last_ts_ms / 1000.0) if last_ts_ms >= 0.0 else 0.0,
                ),
                4,
            )
        stamped = decoder_timestamp_count + estimated_timestamp_count
        if (
            decoder_timestamp_count >= 2
            and stamped > 0
            and (decoder_timestamp_count / float(stamped)) >= config.min_decoder_timestamp_ratio
            and first_decoder_ts_ms is not None
            and last_decoder_ts_ms is not None
        ):
            # Measured between decoder timestamps only: estimates can never lengthen the duration.
            reliable_duration_s = round((last_decoder_ts_ms - first_decoder_ts_ms) / 1000.0, 4)

        if abort_status is None:
            if total_attempted == 0 or decoded_frames == 0:
                abort_status = "PROCESSING_ERROR"
                abort_reason = "FAILED_FRAME_DECODING: Zero frames decoded successfully"
            elif (failed_frames / float(total_attempted)) > config.max_failed_frame_ratio:
                abort_status = "INSUFFICIENT_EVIDENCE"
                abort_reason = (
                    f"EXCESSIVE_MISSING_FRAMES: {failed_frames}/{total_attempted} sampled frames failed to decode"
                )
            elif reliable_duration_s is None:
                abort_status = "INSUFFICIENT_EVIDENCE"
                abort_reason = (
                    "UNRELIABLE_DURATION_TIMESTAMPS: Duration cannot be established reliably "
                    f"(decoder_ts={decoder_timestamp_count}, estimated_ts={estimated_timestamp_count})"
                )
            elif reliable_duration_s < config.min_duration_seconds:
                abort_status = "INSUFFICIENT_EVIDENCE"
                abort_reason = (
                    f"VIDEO_TOO_SHORT: Reliable decoder timestamp span {reliable_duration_s:.2f}s "
                    f"< minimum {config.min_duration_seconds:.2f}s"
                )
    finally:
        cap.release()

    if summary_out is not None:
        final_status = abort_status or "OK"
        final_reason = (abort_reason or "VIDEO_SAMPLED_OK").split(":", 1)[0]
        summary_out["summary"] = VideoStreamSummary(
            status=final_status,
            reason_code=final_reason,
            metadata=metadata,
            decoded_frames=decoded_frames,
            sampled_frames=sampled_frames,
            failed_frames=failed_frames,
            decode_latency_ms=round(decode_ms_acc, 3),
            sampling_latency_ms=round(sample_ms_acc, 3),
            reliable_duration_seconds=reliable_duration_s,
            estimated_duration_seconds=estimated_duration_s,
            error=abort_reason,
            decoder_timestamp_count=decoder_timestamp_count,
            estimated_timestamp_count=estimated_timestamp_count,
        )
