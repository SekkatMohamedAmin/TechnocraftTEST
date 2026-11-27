"""Unit and integration tests for streaming video decoding and temporal facial evidence."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import cv2
import numpy as np
import pytest

from ai.detection.face_detector import DetectedFace, DetectionResult, FaceDetector, load_image
from ai.liveness.temporal_analyzer import (
    TemporalAnalysisConfig,
    analyze_video_temporal_evidence,
)
from ai.liveness.video_decoder import (
    VideoSamplingConfig,
    iter_sampled_video_frames,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_YUNET_PATH = _REPO_ROOT / "ai" / "models" / "face_detection_yunet_2023mar.onnx"
_PERSON_A_1 = _REPO_ROOT / "data" / "synthetic" / "person_a_1.jpg"


def _write_synthetic_video(
    out_path: Path,
    frames: list[np.ndarray],
    fps: float = 30.0,
) -> Path:
    h, w = frames[0].shape[:2]
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(out_path), fourcc, fps, (w, h))
    assert writer.isOpened(), f"Failed to open VideoWriter for {out_path}"
    try:
        for f in frames:
            writer.write(f)
    finally:
        writer.release()
    return out_path


def _make_moving_portrait_frames(
    portrait: np.ndarray,
    count: int = 60,
    size: tuple[int, int] = (480, 480),
    shift_px: int = 2,
) -> list[np.ndarray]:
    w, h = size
    resized = cv2.resize(portrait, (w - 40, h - 40), interpolation=cv2.INTER_AREA)
    frames: list[np.ndarray] = []
    for i in range(count):
        canvas = np.full((h, w, 3), 128, dtype=np.uint8)
        dx = (i * shift_px) % 36
        canvas[20 : h - 20, dx : dx + (w - 40)] = resized
        frames.append(canvas)
    return frames


def test_valid_moving_face_video_passes_temporal_evidence(tmp_path: Path) -> None:
    img, err = load_image(_PERSON_A_1)
    assert img is not None and err is None
    frames = _make_moving_portrait_frames(img, count=60, shift_px=2)
    vid = _write_synthetic_video(tmp_path / "valid_moving.avi", frames, fps=30.0)

    detector = FaceDetector(_YUNET_PATH)
    res = analyze_video_temporal_evidence(
        vid,
        detector=detector,
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=6, min_duration_seconds=1.5),
    )
    assert res.overall_status == "PASS"
    assert res.overall_status not in ("LIVE", "SPOOF")
    assert res.presence_consistency_status == "PASS"
    assert res.quality_consistency_status == "PASS"
    assert res.temporal_variation_status == "PASS"
    assert "TEMPORAL_EVIDENCE_COLLECTED" in res.reason_codes
    assert res.sampled_frames >= 4
    assert res.usable_frames >= 3
    assert res.temporal_metrics is not None
    assert res.temporal_metrics.bbox_center_displacement_px is not None
    assert res.temporal_metrics.bbox_center_displacement_px > 0.0


def test_static_frozen_face_video_fails_temporal_variation(tmp_path: Path) -> None:
    img, _ = load_image(_PERSON_A_1)
    assert img is not None
    resized = cv2.resize(img, (480, 480), interpolation=cv2.INTER_AREA)
    frames = [resized.copy() for _ in range(45)]
    vid = _write_synthetic_video(tmp_path / "static_face.avi", frames, fps=30.0)

    detector = FaceDetector(_YUNET_PATH)
    res = analyze_video_temporal_evidence(
        vid,
        detector=detector,
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=5, min_duration_seconds=1.0),
    )
    assert res.overall_status == "FAIL"
    assert res.temporal_variation_status == "FAIL"
    assert "STATIC_FRAME_SEQUENCE" in res.reason_codes


def test_no_face_video_returns_fail(tmp_path: Path) -> None:
    blank = np.full((320, 320, 3), 120, dtype=np.uint8)
    vid = _write_synthetic_video(tmp_path / "no_face.avi", [blank.copy() for _ in range(45)], fps=30.0)

    detector = FaceDetector(_YUNET_PATH)
    res = analyze_video_temporal_evidence(
        vid,
        detector=detector,
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=4, min_duration_seconds=1.0),
    )
    assert res.overall_status == "FAIL"
    assert res.presence_consistency_status == "FAIL"
    assert res.quality_consistency_status == "NOT_MEASURABLE"
    assert res.temporal_variation_status == "NOT_MEASURABLE"
    assert "NO_FACE_DETECTED" in res.reason_codes


def test_multiple_faces_video_never_selects_arbitrary_face(tmp_path: Path) -> None:
    img, _ = load_image(_PERSON_A_1)
    assert img is not None
    face_half = cv2.resize(img, (320, 480), interpolation=cv2.INTER_AREA)
    side_by_side = np.hstack([face_half, face_half])
    vid = _write_synthetic_video(tmp_path / "multi_face.avi", [side_by_side for _ in range(45)], fps=30.0)

    detector = FaceDetector(_YUNET_PATH)
    res = analyze_video_temporal_evidence(
        vid,
        detector=detector,
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=4, min_duration_seconds=1.0),
    )
    assert res.overall_status == "FAIL"
    assert res.presence_consistency_status == "FAIL"
    assert "MULTIPLE_FACES_DETECTED" in res.reason_codes
    assert res.usable_frames == 0


def test_missing_corrupted_unsupported_and_short_videos(tmp_path: Path) -> None:
    detector = FaceDetector(_YUNET_PATH)

    # Missing file
    res_missing = analyze_video_temporal_evidence(tmp_path / "does_not_exist.avi", detector=detector)
    assert res_missing.overall_status == "PROCESSING_ERROR"
    assert "FILE_NOT_FOUND" in res_missing.reason_codes

    # Unsupported format
    bad_ext = tmp_path / "clip.txt"
    bad_ext.write_text("not video", encoding="utf-8")
    res_ext = analyze_video_temporal_evidence(bad_ext, detector=detector)
    assert res_ext.overall_status == "PROCESSING_ERROR"
    assert "UNSUPPORTED_FORMAT" in res_ext.reason_codes

    # Corrupted video
    corrupt = tmp_path / "corrupt.avi"
    corrupt.write_bytes(b"not-a-valid-video-container")
    res_corrupt = analyze_video_temporal_evidence(corrupt, detector=detector)
    assert res_corrupt.overall_status == "PROCESSING_ERROR"
    assert "CORRUPTED_VIDEO" in res_corrupt.reason_codes

    # Too short video (0.5s < 1.5s min_duration_seconds)
    blank = np.full((240, 240, 3), 100, dtype=np.uint8)
    short_vid = _write_synthetic_video(tmp_path / "short.avi", [blank.copy() for _ in range(15)], fps=30.0)
    res_short = analyze_video_temporal_evidence(
        short_vid,
        detector=detector,
        sampling_config=VideoSamplingConfig(min_duration_seconds=1.5),
    )
    assert res_short.overall_status == "INSUFFICIENT_EVIDENCE"
    assert "VIDEO_TOO_SHORT" in res_short.reason_codes


def test_configurable_sampling_timestamps_and_memory_safe_generator(tmp_path: Path) -> None:
    blank = np.full((240, 240, 3), 100, dtype=np.uint8)
    vid = _write_synthetic_video(tmp_path / "timing.avi", [blank.copy() for _ in range(90)], fps=30.0)

    summary_out: dict[str, object] = {}
    cfg = VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=4, min_duration_seconds=1.0)
    gen = iter_sampled_video_frames(vid, config=cfg, summary_out=summary_out)

    # Generator yields lazily one frame at a time
    first = next(gen)
    assert first.frame_index == 0
    assert first.timestamp_ms == 0.0
    remaining = list(gen)
    sampled = [first, *remaining]

    assert len(sampled) == 4
    assert [f.frame_index for f in sampled] == [0, 15, 30, 45]
    timestamps = [f.timestamp_ms for f in sampled]
    assert timestamps == sorted(timestamps)
    assert timestamps[-1] > timestamps[0]


def test_failed_frame_decoding_and_excessive_missing_frames(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dummy = tmp_path / "fake.avi"
    dummy.write_bytes(b"placeholder")

    # 1. All sampled frames fail to retrieve -> PROCESSING_ERROR (FAILED_FRAME_DECODING)
    def make_cap(fail_pattern: list[bool]) -> MagicMock:
        cap = MagicMock()
        cap.isOpened.return_value = True
        props = {
            cv2.CAP_PROP_FPS: 30.0,
            cv2.CAP_PROP_FRAME_COUNT: 60.0,
            cv2.CAP_PROP_FRAME_WIDTH: 320.0,
            cv2.CAP_PROP_FRAME_HEIGHT: 240.0,
            cv2.CAP_PROP_POS_MSEC: 0.0,
        }
        cap.get.side_effect = lambda p: props.get(p, 0.0)
        grab_idx = {"i": 0}

        def grab() -> bool:
            if grab_idx["i"] >= 60:
                return False
            grab_idx["i"] += 1
            return True

        ret_idx = {"i": 0}
        valid_frame = np.full((240, 320, 3), 120, dtype=np.uint8)

        def retrieve():
            i = ret_idx["i"]
            ret_idx["i"] += 1
            ok = fail_pattern[i] if i < len(fail_pattern) else False
            return (True, valid_frame) if ok else (False, None)

        cap.grab.side_effect = grab
        cap.retrieve.side_effect = retrieve
        return cap

    monkeypatch.setattr(cv2, "VideoCapture", lambda _: make_cap([False, False, False, False]))
    detector = FaceDetector(_YUNET_PATH)
    res_all_fail = analyze_video_temporal_evidence(
        dummy,
        detector=detector,
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=4, min_duration_seconds=1.0),
    )
    assert res_all_fail.overall_status == "PROCESSING_ERROR"
    assert "FAILED_FRAME_DECODING" in res_all_fail.reason_codes

    # 2. Excessive missing frames (2/4 fail > 0.25 ratio) -> INSUFFICIENT_EVIDENCE
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: make_cap([True, False, True, False]))
    res_excessive = analyze_video_temporal_evidence(
        dummy,
        detector=detector,
        sampling_config=VideoSamplingConfig(
            sample_interval_seconds=0.5,
            max_sampled_frames=4,
            min_duration_seconds=1.0,
            max_failed_frame_ratio=0.25,
        ),
    )
    assert res_excessive.overall_status == "INSUFFICIENT_EVIDENCE"
    assert "EXCESSIVE_MISSING_FRAMES" in res_excessive.reason_codes


def test_detector_error_quality_failure_and_insufficient_temporal_evidence(tmp_path: Path) -> None:
    blank = np.full((320, 320, 3), 120, dtype=np.uint8)
    vid = _write_synthetic_video(tmp_path / "mocked.avi", [blank.copy() for _ in range(45)], fps=30.0)

    # 1. Detector errors on all frames -> PROCESSING_ERROR
    err_detector = MagicMock(spec=FaceDetector)
    err_detector.detect.return_value = DetectionResult(
        status="ERROR",
        face_count=0,
        faces=[],
        selected_face=None,
        input_size=(320, 320),
        resize_mode="aspect_dynamic",
        latency_ms=1.0,
        error="Mocked detector error",
    )
    res_err = analyze_video_temporal_evidence(
        vid,
        detector=err_detector,
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=3, min_duration_seconds=1.0),
    )
    assert res_err.overall_status == "PROCESSING_ERROR"
    assert "DETECTOR_ERROR" in res_err.reason_codes

    # 2. Tiny face bbox -> QualityAssessor returns RETAKE_REQUIRED -> QUALITY_CHECK_FAILED
    tiny_face = DetectedFace(
        bbox=(100.0, 100.0, 20.0, 20.0),
        score=0.95,
        landmarks_5pt=np.array([[105, 108], [115, 108], [110, 112], [107, 116], [113, 116]], dtype=np.float32),
        raw_row=np.zeros(15, dtype=np.float32),
    )
    qual_fail_detector = MagicMock(spec=FaceDetector)
    qual_fail_detector.detect.return_value = DetectionResult(
        status="OK",
        face_count=1,
        faces=[tiny_face],
        selected_face=tiny_face,
        input_size=(320, 320),
        resize_mode="aspect_dynamic",
        latency_ms=1.0,
    )
    res_qual = analyze_video_temporal_evidence(
        vid,
        detector=qual_fail_detector,
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=3, min_duration_seconds=1.0),
    )
    assert res_qual.overall_status == "FAIL"
    assert res_qual.quality_consistency_status == "FAIL"
    assert "QUALITY_CHECK_FAILED" in res_qual.reason_codes

    # 3. Only 2 sampled frames when min_sampled_frames=4 -> INSUFFICIENT_EVIDENCE
    img, _ = load_image(_PERSON_A_1)
    assert img is not None
    vid_short = _write_synthetic_video(
        tmp_path / "two_samples.avi",
        _make_moving_portrait_frames(img, count=35),
        fps=30.0,
    )
    res_insuff = analyze_video_temporal_evidence(
        vid_short,
        detector=FaceDetector(_YUNET_PATH),
        sampling_config=VideoSamplingConfig(sample_interval_seconds=1.0, max_sampled_frames=2, min_duration_seconds=1.0),
        analysis_config=TemporalAnalysisConfig(min_sampled_frames=4),
    )
    assert res_insuff.overall_status == "INSUFFICIENT_EVIDENCE"
    assert "INSUFFICIENT_SAMPLED_FRAMES" in res_insuff.reason_codes


def test_unreliable_metadata_zero_fps_lying_frame_count_and_non_monotonic_pos_msec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dummy = tmp_path / "meta.avi"
    dummy.write_bytes(b"placeholder")
    detector = FaceDetector(_YUNET_PATH)

    # 1. Zero FPS -> CORRUPTED_VIDEO
    cap_zero_fps = MagicMock()
    cap_zero_fps.isOpened.return_value = True
    cap_zero_fps.get.side_effect = lambda p: {cv2.CAP_PROP_FPS: 0.0, cv2.CAP_PROP_FRAME_COUNT: 60.0, cv2.CAP_PROP_FRAME_WIDTH: 320.0, cv2.CAP_PROP_FRAME_HEIGHT: 240.0}.get(p, 0.0)
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: cap_zero_fps)
    res_zero = analyze_video_temporal_evidence(dummy, detector=detector)
    assert res_zero.overall_status == "PROCESSING_ERROR"
    assert "CORRUPTED_VIDEO" in res_zero.reason_codes
    assert cap_zero_fps.release.called

    # 2. Lying frame_count (claims 150 frames = 5s, actual EOF at 10 frames = 0.33s) -> VIDEO_TOO_SHORT
    valid_frame = np.full((240, 320, 3), 120, dtype=np.uint8)
    cap_lying = MagicMock()
    cap_lying.isOpened.return_value = True
    cap_lying.get.side_effect = lambda p: {cv2.CAP_PROP_FPS: 30.0, cv2.CAP_PROP_FRAME_COUNT: 150.0, cv2.CAP_PROP_FRAME_WIDTH: 320.0, cv2.CAP_PROP_FRAME_HEIGHT: 240.0, cv2.CAP_PROP_POS_MSEC: 0.0}.get(p, 0.0)
    grabs = {"n": 0}

    def grab_10() -> bool:
        if grabs["n"] >= 10:
            return False
        grabs["n"] += 1
        return True

    cap_lying.grab.side_effect = grab_10
    cap_lying.retrieve.return_value = (True, valid_frame)
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: cap_lying)
    res_lying = analyze_video_temporal_evidence(
        dummy,
        detector=detector,
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=5, min_duration_seconds=1.0),
    )
    # POS_MSEC is constantly 0.0, so only frame 0 carries a decoder timestamp and the
    # duration cannot be established: the decoder must fail closed on unreliable timestamps
    # before it can evaluate the (lying) metadata duration.
    assert res_lying.overall_status == "INSUFFICIENT_EVIDENCE"
    assert "UNRELIABLE_DURATION_TIMESTAMPS" in res_lying.reason_codes

    # 2b. Same lying frame_count, but with monotonic decoder timestamps (10 frames @ 30 fps
    # = ~0.3s actual span) -> reliable duration is measured and VIDEO_TOO_SHORT is reported.
    cap_lying_ts = MagicMock()
    cap_lying_ts.isOpened.return_value = True
    grabs_ts = {"n": 0}
    lying_meta = {cv2.CAP_PROP_FPS: 30.0, cv2.CAP_PROP_FRAME_COUNT: 150.0, cv2.CAP_PROP_FRAME_WIDTH: 320.0, cv2.CAP_PROP_FRAME_HEIGHT: 240.0}

    def lying_ts_get(p: int) -> float:
        if p == cv2.CAP_PROP_POS_MSEC:
            return max(grabs_ts["n"] - 1, 0) * (1000.0 / 30.0)
        return lying_meta.get(p, 0.0)

    def grab_10_ts() -> bool:
        if grabs_ts["n"] >= 10:
            return False
        grabs_ts["n"] += 1
        return True

    cap_lying_ts.get.side_effect = lying_ts_get
    cap_lying_ts.grab.side_effect = grab_10_ts
    cap_lying_ts.retrieve.return_value = (True, valid_frame)
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: cap_lying_ts)
    res_lying_ts = analyze_video_temporal_evidence(
        dummy,
        detector=detector,
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.1, max_sampled_frames=5, min_duration_seconds=1.0),
    )
    assert res_lying_ts.overall_status == "INSUFFICIENT_EVIDENCE"
    assert "VIDEO_TOO_SHORT" in res_lying_ts.reason_codes

    # 3. Non-monotonic CAP_PROP_POS_MSEC (0, 500, 400, 0) -> timestamps remain strictly monotonic
    cap_vfr = MagicMock()
    cap_vfr.isOpened.return_value = True
    pos_seq = iter([0.0, 500.0, 400.0, 0.0])
    def get_vfr(p: int) -> float:
        if p == cv2.CAP_PROP_POS_MSEC:
            return next(pos_seq, 0.0)
        return {cv2.CAP_PROP_FPS: 30.0, cv2.CAP_PROP_FRAME_COUNT: 90.0, cv2.CAP_PROP_FRAME_WIDTH: 320.0, cv2.CAP_PROP_FRAME_HEIGHT: 240.0}.get(p, 0.0)

    grabs_vfr = {"n": 0}
    cap_vfr.get.side_effect = get_vfr
    cap_vfr.grab.side_effect = lambda: (grabs_vfr.__setitem__("n", grabs_vfr["n"] + 1) or True) if grabs_vfr["n"] < 90 else False
    cap_vfr.retrieve.return_value = (True, valid_frame)
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: cap_vfr)
    sampled = list(iter_sampled_video_frames(dummy, config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=4, min_duration_seconds=1.0)))
    ts = [s.timestamp_ms for s in sampled]
    assert len(ts) == 4
    assert all(ts[i] < ts[i + 1] for i in range(len(ts) - 1))
    assert [s.timestamp_source for s in sampled] == ["decoder", "decoder", "estimated", "estimated"]


def test_low_res_mid_video_multiface_disappearing_face_and_exception_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    img, _ = load_image(_PERSON_A_1)
    assert img is not None

    # 1. Very low-resolution video (120x120 < 160x160) -> INVALID_DIMENSIONS
    tiny_vid = _write_synthetic_video(
        tmp_path / "tiny.avi",
        [np.full((120, 120, 3), 120, dtype=np.uint8) for _ in range(45)],
        fps=30.0,
    )
    res_tiny = analyze_video_temporal_evidence(tiny_vid, detector=FaceDetector(_YUNET_PATH))
    assert res_tiny.overall_status == "INSUFFICIENT_EVIDENCE"
    assert "INVALID_DIMENSIONS" in res_tiny.reason_codes

    # 2. Multiple faces appear mid-video (frames 0..29 single face, 30..59 two faces) -> FAIL
    single = cv2.resize(img, (640, 480), interpolation=cv2.INTER_AREA)
    half = cv2.resize(img, (320, 480), interpolation=cv2.INTER_AREA)
    double = np.hstack([half, half])
    vid_mid_multi = _write_synthetic_video(
        tmp_path / "mid_multi.avi",
        [single] * 30 + [double] * 30,
        fps=30.0,
    )
    res_multi = analyze_video_temporal_evidence(
        vid_mid_multi,
        detector=FaceDetector(_YUNET_PATH),
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=4, min_duration_seconds=1.0),
    )
    assert res_multi.overall_status == "FAIL"
    assert "MULTIPLE_FACES_DETECTED" in res_multi.reason_codes

    # 3. Face disappearing and reappearing (2 moving OK, 2 NO_FACE out of 4 -> 0.5 < 0.75) -> INSUFFICIENT_EVIDENCE
    moving_pair = _make_moving_portrait_frames(img, count=60, size=(640, 480), shift_px=2)
    blank_480 = np.full((480, 640, 3), 120, dtype=np.uint8)
    vid_disappear = _write_synthetic_video(
        tmp_path / "disappear.avi",
        moving_pair[:15] + [blank_480] * 30 + moving_pair[45:60],
        fps=30.0,
    )
    res_dis = analyze_video_temporal_evidence(
        vid_disappear,
        detector=FaceDetector(_YUNET_PATH),
        sampling_config=VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=4, min_duration_seconds=1.0),
    )
    assert res_dis.overall_status == "INSUFFICIENT_EVIDENCE"
    assert "INCONSISTENT_FACE_PRESENCE" in res_dis.reason_codes

    # 4. Resource release after exception mid-iteration
    released_caps: list[MagicMock] = []
    real_vc = cv2.VideoCapture

    class TrackingCap:
        def __init__(self, path: str) -> None:
            self._cap = real_vc(path)
            self.released = False
            released_caps.append(self)

        def isOpened(self) -> bool:
            return self._cap.isOpened()

        def get(self, prop: int) -> float:
            return self._cap.get(prop)

        def grab(self) -> bool:
            return self._cap.grab()

        def retrieve(self):
            return self._cap.retrieve()

        def release(self) -> None:
            self.released = True
            self._cap.release()

    monkeypatch.setattr(cv2, "VideoCapture", TrackingCap)
    gen = iter_sampled_video_frames(vid_disappear)
    _ = next(gen)
    gen.close()
    assert len(released_caps) >= 1 and all(c.released for c in released_caps)
