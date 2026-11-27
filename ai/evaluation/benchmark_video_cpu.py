"""Reproducible CPU-first benchmark for video decoding, sampling, and temporal facial evidence.

Measures sequential CPU performance on a synthetic 3-second (90 frames @ 30 fps)
selfie video without assuming real-time capability.
"""

from __future__ import annotations

import json
import platform
import tempfile
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import psutil

from ai.detection.face_detector import FaceDetector, load_image
from ai.liveness.temporal_analyzer import analyze_video_temporal_evidence
from ai.liveness.video_decoder import VideoSamplingConfig
from ai.quality.quality_assessor import QualityAssessor

DEFAULT_YUNET = Path("ai/models/face_detection_yunet_2023mar.onnx")
DEFAULT_PORTRAIT = Path("data/synthetic/person_a_1.jpg")
DEFAULT_OUT = Path("ai/evaluation/results/cpu_benchmark_video_temporal.json")


def _rss_mb() -> float:
    return psutil.Process().memory_info().rss / (1024.0 * 1024.0)


def _stats(values: list[float]) -> dict[str, float]:
    arr = np.asarray(values, dtype=np.float64)
    return {
        "avg_ms": round(float(np.mean(arr)), 3),
        "median_ms": round(float(np.median(arr)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "std_ms": round(float(np.std(arr)), 3),
    }


def run_video_cpu_benchmark(
    yunet_path: Path = DEFAULT_YUNET,
    portrait_path: Path = DEFAULT_PORTRAIT,
    warmup_runs: int = 2,
    measured_runs: int = 10,
    max_sampled_frames: int = 6,
) -> dict[str, Any]:
    rss_before = _rss_mb()
    t0 = time.perf_counter()
    detector = FaceDetector(yunet_path)
    yunet_load_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    assessor = QualityAssessor()
    rss_after_load = _rss_mb()

    img, err = load_image(portrait_path)
    if img is None:
        raise RuntimeError(f"Failed to load portrait: {err}")

    resized = cv2.resize(img, (440, 440), interpolation=cv2.INTER_AREA)

    with tempfile.TemporaryDirectory() as tmp_dir:
        vid_path = Path(tmp_dir) / "bench_3s.avi"
        writer = cv2.VideoWriter(str(vid_path), cv2.VideoWriter_fourcc(*"MJPG"), 30.0, (480, 480))
        try:
            for i in range(90):  # 3.0s @ 30fps
                canvas = np.full((480, 480, 3), 128, dtype=np.uint8)
                dx = (i * 2) % 36
                canvas[20:460, dx : dx + 440] = resized
                writer.write(canvas)
        finally:
            writer.release()

        cfg = VideoSamplingConfig(sample_interval_seconds=0.5, max_sampled_frames=max_sampled_frames, min_duration_seconds=1.0)

        for _ in range(warmup_runs):
            analyze_video_temporal_evidence(vid_path, detector=detector, quality_assessor=assessor, sampling_config=cfg)

        decode_times: list[float] = []
        sampling_times: list[float] = []
        det_times: list[float] = []
        qual_times: list[float] = []
        temp_times: list[float] = []
        total_times: list[float] = []
        peak_rss = _rss_mb()
        last_status = ""

        for _ in range(measured_runs):
            res = analyze_video_temporal_evidence(
                vid_path, detector=detector, quality_assessor=assessor, sampling_config=cfg
            )
            last_status = res.overall_status
            decode_times.append(res.latency.decode_ms)
            sampling_times.append(res.latency.sampling_ms)
            det_times.append(res.latency.detection_ms)
            qual_times.append(res.latency.quality_ms)
            temp_times.append(res.latency.temporal_analysis_ms)
            total_times.append(res.latency.total_ms)
            peak_rss = max(peak_rss, _rss_mb())

    return {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "opencv_version": cv2.__version__,
            "opencv_threads": cv2.getNumThreads(),
        },
        "video_spec": {
            "duration_s": 3.0,
            "fps": 30.0,
            "resolution": "480x480",
            "max_sampled_frames": max_sampled_frames,
            "warmup_runs": warmup_runs,
            "measured_runs": measured_runs,
            "overall_status": last_status,
        },
        "model_load_ms": yunet_load_ms,
        "memory_mb": {
            "rss_before_load": round(rss_before, 2),
            "rss_after_load": round(rss_after_load, 2),
            "rss_peak": round(peak_rss, 2),
        },
        "stages": {
            "decode": _stats(decode_times),
            "sampling": _stats(sampling_times),
            "detection": _stats(det_times),
            "quality": _stats(qual_times),
            "temporal_analysis": _stats(temp_times),
            "end_to_end": _stats(total_times),
        },
    }


def main() -> None:
    report = run_video_cpu_benchmark()
    DEFAULT_OUT.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
