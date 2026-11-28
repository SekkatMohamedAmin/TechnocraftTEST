"""Mobile-encoder timestamp quirks (KI-11) and decoder resource caps.

Phone MP4/MOV files routinely carry a few repeated 0 ms timestamps at the start (edit lists,
B-frame reordering), occasional duplicate timestamps (variable frame rate) and a 0 ms reading on
the last frame. Such files must be accepted, while files whose timestamps cannot be trusted
(constant zero, mostly duplicates) must still fail closed, and estimated timestamps must never
lengthen the measured duration.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np
import pytest

from ai.liveness.video_decoder import (
    VideoSamplingConfig,
    VideoStreamSummary,
    iter_sampled_video_frames,
)

_FPS = 30.0
_FRAME_MS = 1000.0 / _FPS


class _FakeCapture:
    """Minimal cv2.VideoCapture stand-in: `pos_ms(i)` is POS_MSEC after grabbing frame i."""

    def __init__(
        self,
        n_frames: int,
        pos_ms: Callable[[int], float],
        width: int = 320,
        height: int = 240,
        fps: float = _FPS,
        reported_frames: Optional[int] = None,
        on_grab: Optional[Callable[[], None]] = None,
    ) -> None:
        self._n = n_frames
        self._pos_ms = pos_ms
        self._meta = {
            cv2.CAP_PROP_FPS: fps,
            cv2.CAP_PROP_FRAME_COUNT: float(n_frames if reported_frames is None else reported_frames),
            cv2.CAP_PROP_FRAME_WIDTH: float(width),
            cv2.CAP_PROP_FRAME_HEIGHT: float(height),
        }
        self._frame = np.full((min(height, 240), min(width, 320), 3), 120, dtype=np.uint8)
        self._i = -1
        self._on_grab = on_grab
        self.released = False

    def isOpened(self) -> bool:  # noqa: N802 - mirrors the OpenCV API
        return True

    def get(self, prop: int) -> float:
        if prop == cv2.CAP_PROP_POS_MSEC:
            return self._pos_ms(self._i)
        return self._meta.get(prop, 0.0)

    def grab(self) -> bool:
        if self._on_grab is not None:
            self._on_grab()
        if self._i + 1 >= self._n:
            return False
        self._i += 1
        return True

    def retrieve(self) -> tuple[bool, np.ndarray]:
        return True, self._frame

    def release(self) -> None:
        self.released = True


def _run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cap: _FakeCapture,
    config: Optional[VideoSamplingConfig] = None,
) -> tuple[list, VideoStreamSummary]:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"placeholder")
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: cap)
    cfg = config or VideoSamplingConfig(sample_interval_seconds=1.0 / _FPS, max_sampled_frames=300)
    info: dict[str, object] = {}
    frames = list(iter_sampled_video_frames(video, config=cfg, summary_out=info))
    summary = info["summary"]
    assert isinstance(summary, VideoStreamSummary)
    return frames, summary


def _assert_strictly_increasing(frames: list) -> None:
    ts = [f.timestamp_ms for f in frames]
    assert all(a < b for a, b in zip(ts, ts[1:])), ts


def test_leading_zero_timestamps_with_clock_restart_are_accepted(tmp_path, monkeypatch) -> None:
    # Frames 0-3 all report 0 ms, then the clock restarts at 33 ms (edit-list / B-frame start).
    # Before the fix the estimated clock ran ahead and no decoder timestamp could ever catch up.
    cap = _FakeCapture(90, lambda i: 0.0 if i <= 3 else (i - 3) * _FRAME_MS)
    frames, summary = _run(tmp_path, monkeypatch, cap)
    assert summary.status == "OK", summary
    assert summary.reliable_duration_seconds is not None
    assert summary.reliable_duration_seconds == pytest.approx((89 - 3) * _FRAME_MS / 1000.0, abs=1e-3)
    assert summary.estimated_timestamp_count == 3
    assert sum(f.timestamp_source == "decoder" for f in frames) == 87
    _assert_strictly_increasing(frames)


def test_sparse_duplicates_and_zero_last_frame_are_accepted(tmp_path, monkeypatch) -> None:
    duplicates = {20, 45, 70}

    def pos(i: int) -> float:
        if i == 89:
            return 0.0  # end-of-stream reading
        return (i - 1) * _FRAME_MS if i in duplicates else i * _FRAME_MS

    frames, summary = _run(tmp_path, monkeypatch, _FakeCapture(90, pos))
    assert summary.status == "OK", summary
    assert summary.estimated_timestamp_count == 4
    # The span is measured between decoder timestamps only (frame 0 .. frame 88).
    assert summary.reliable_duration_seconds == pytest.approx(88 * _FRAME_MS / 1000.0, abs=1e-3)
    _assert_strictly_increasing(frames)


def test_constant_zero_timestamps_still_fail_closed(tmp_path, monkeypatch) -> None:
    _, summary = _run(tmp_path, monkeypatch, _FakeCapture(90, lambda i: 0.0))
    assert summary.status == "INSUFFICIENT_EVIDENCE"
    assert summary.reason_code == "UNRELIABLE_DURATION_TIMESTAMPS"


def test_mostly_duplicate_timestamps_still_fail_closed(tmp_path, monkeypatch) -> None:
    # Every other frame repeats the previous timestamp: only ~50 % decoder coverage.
    frames, summary = _run(tmp_path, monkeypatch, _FakeCapture(90, lambda i: (i - (i % 2)) * _FRAME_MS))
    assert summary.status == "INSUFFICIENT_EVIDENCE"
    assert summary.reason_code == "UNRELIABLE_DURATION_TIMESTAMPS"
    _assert_strictly_increasing(frames)


def test_estimated_timestamps_never_lengthen_the_duration(tmp_path, monkeypatch) -> None:
    # The decoder clock freezes at 0.9 s for the last 10 % of frames. Estimates would claim
    # ~1.3 s; the measured span must stay at the decoder span, so the clip is too short.
    def pos(i: int) -> float:
        return min(i, 27) * _FRAME_MS

    cap = _FakeCapture(30, pos)
    _, summary = _run(
        tmp_path,
        monkeypatch,
        cap,
        VideoSamplingConfig(sample_interval_seconds=1.0 / _FPS, max_sampled_frames=300, min_duration_seconds=1.0),
    )
    assert summary.estimated_timestamp_count == 2
    assert summary.reliable_duration_seconds == pytest.approx(27 * _FRAME_MS / 1000.0, abs=1e-3)
    assert summary.status == "INSUFFICIENT_EVIDENCE"
    assert summary.reason_code == "VIDEO_TOO_SHORT"


def test_decoder_timestamps_beyond_max_duration_are_rejected(tmp_path, monkeypatch) -> None:
    # The container reports no frame count (common for VFR/WebM) but the stream really runs 40 s.
    cap = _FakeCapture(1200, lambda i: i * _FRAME_MS, reported_frames=0)
    _, summary = _run(
        tmp_path,
        monkeypatch,
        cap,
        VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=300, max_duration_seconds=30.0),
    )
    assert summary.status == "INSUFFICIENT_EVIDENCE"
    assert summary.reason_code == "VIDEO_TOO_LONG"


def test_oversized_resolution_is_rejected_before_decoding(tmp_path, monkeypatch) -> None:
    cap = _FakeCapture(90, lambda i: i * _FRAME_MS, width=7680, height=4320)
    frames, summary = _run(tmp_path, monkeypatch, cap)
    assert frames == []
    assert summary.status == "PROCESSING_ERROR"
    assert summary.reason_code == "VIDEO_TOO_LARGE"


def test_grab_budget_stops_runaway_streams(tmp_path, monkeypatch) -> None:
    # A stream that never reaches EOF (lying metadata, no usable timestamps) is cut off.
    cap = _FakeCapture(10**9, lambda i: 0.0, reported_frames=0)
    _, summary = _run(
        tmp_path,
        monkeypatch,
        cap,
        VideoSamplingConfig(sample_interval_seconds=10.0, max_sampled_frames=5, max_grabbed_frames=500),
    )
    assert summary.status == "PROCESSING_ERROR"
    assert summary.reason_code == "DECODE_BUDGET_EXCEEDED"
    assert cap.released


def test_wall_clock_budget_stops_slow_decodes(tmp_path, monkeypatch) -> None:
    clock = {"t": 0.0}

    def tick() -> None:
        clock["t"] += 0.5  # each grab "takes" 0.5 s

    monkeypatch.setattr("ai.liveness.video_decoder.time.perf_counter", lambda: clock["t"])
    cap = _FakeCapture(90, lambda i: i * _FRAME_MS, on_grab=tick)
    _, summary = _run(
        tmp_path,
        monkeypatch,
        cap,
        VideoSamplingConfig(sample_interval_seconds=1.0 / _FPS, max_sampled_frames=300, max_decode_seconds=5.0),
    )
    assert summary.status == "PROCESSING_ERROR"
    assert summary.reason_code == "DECODE_BUDGET_EXCEEDED"
