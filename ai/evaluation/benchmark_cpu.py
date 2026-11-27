"""Reproducible CPU-first benchmark for YuNet + SFace (Milestone 1.5).

Designed for sequential execution on Intel Core i5-4310M (2C/4T, 16 GB RAM)
and importable from Kaggle CPU notebooks.
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import psutil

from ai.detection.face_detector import FaceDetector, ResizeMode, load_image
from ai.pipeline.match_experiment import match_image_pair
from ai.quality.quality_assessor import QualityAssessor
from ai.recognition.face_recognizer import FaceRecognizer

DEFAULT_YUNET = Path("ai/models/face_detection_yunet_2023mar.onnx")
DEFAULT_SFACE = Path("ai/models/face_recognition_sface_2021dec.onnx")
DEFAULT_IMG_A = Path("data/synthetic/person_a_1.jpg")
DEFAULT_IMG_B_SAME = Path("data/synthetic/person_a_2.jpg")
DEFAULT_IMG_B_DIFF = Path("data/synthetic/person_b_1.jpg")
DEFAULT_OUT = Path("ai/evaluation/results/cpu_benchmark_milestone1_5.json")


@dataclass
class ResolutionBenchmark:
    target_resolution: str
    resize_mode: str
    actual_input_a: str
    actual_input_b: str
    warmup_runs: int
    measured_runs: int
    detection_avg_ms: float
    detection_median_ms: float
    detection_p95_ms: float
    detection_std_ms: float
    recognition_avg_ms: float
    recognition_median_ms: float
    recognition_p95_ms: float
    recognition_std_ms: float
    pair_total_avg_ms: float
    pair_total_median_ms: float
    pair_total_p95_ms: float
    pair_total_std_ms: float
    same_person_similarity: float | None
    diff_person_similarity: float | None
    rss_during_infer_mb: float


def _rss_mb() -> float:
    return psutil.Process().memory_info().rss / (1024.0 * 1024.0)


def _stats(values: list[float]) -> tuple[float, float, float, float]:
    arr = np.asarray(values, dtype=np.float64)
    return (
        float(np.mean(arr)),
        float(np.median(arr)),
        float(np.percentile(arr, 95)),
        float(np.std(arr)),
    )


def run_cpu_benchmark(
    yunet_path: Path = DEFAULT_YUNET,
    sface_path: Path = DEFAULT_SFACE,
    img_a_path: Path = DEFAULT_IMG_A,
    img_b_same_path: Path = DEFAULT_IMG_B_SAME,
    img_b_diff_path: Path = DEFAULT_IMG_B_DIFF,
    resolutions: tuple[tuple[int, int], ...] = ((320, 320), (640, 640)),
    resize_mode: ResizeMode = "aspect_dynamic",
    warmup_runs: int = 5,
    measured_runs: int = 100,
) -> dict[str, Any]:
    """Run sequential CPU benchmark measuring init time, warm-up avg/median/p95/std, and RSS."""
    rss_before_mb = _rss_mb()

    t0 = time.perf_counter()
    detector = FaceDetector(yunet_path)
    yunet_load_ms = (time.perf_counter() - t0) * 1000.0
    rss_after_yunet_mb = _rss_mb()

    t1 = time.perf_counter()
    recognizer = FaceRecognizer(sface_path)
    sface_load_ms = (time.perf_counter() - t1) * 1000.0
    rss_after_sface_mb = _rss_mb()

    assessor = QualityAssessor()

    img_a, err_a = load_image(img_a_path)
    img_b_same, err_bs = load_image(img_b_same_path)
    img_b_diff, err_bd = load_image(img_b_diff_path)
    if img_a is None or img_b_same is None or img_b_diff is None:
        raise RuntimeError(f"Failed to load benchmark images: {err_a or err_bs or err_bd}")

    res_results: list[ResolutionBenchmark] = []
    for target_size in resolutions:
        res_label = f"{target_size[0]}x{target_size[1]}"

        for _ in range(warmup_runs):
            match_image_pair(
                img_a, img_b_same, detector, recognizer, target_size=target_size, resize_mode=resize_mode
            )

        det_latencies: list[float] = []
        rec_latencies: list[float] = []
        total_latencies: list[float] = []
        same_sim: float | None = None
        diff_sim: float | None = None
        input_a_str = ""
        input_b_str = ""

        for _ in range(measured_runs):
            res_same = match_image_pair(
                img_a, img_b_same, detector, recognizer, target_size=target_size, resize_mode=resize_mode
            )
            if res_same.status == "OK":
                same_sim = res_same.cosine_similarity
                input_a_str = f"{res_same.detection_a.input_size[0]}x{res_same.detection_a.input_size[1]}"
                input_b_str = f"{res_same.detection_b.input_size[0]}x{res_same.detection_b.input_size[1]}"
                det_latencies.append(
                    (res_same.detection_a.latency_ms + res_same.detection_b.latency_ms) / 2.0
                )
                assert res_same.embedding_a is not None and res_same.embedding_b is not None
                rec_latencies.append(
                    (res_same.embedding_a.latency_ms + res_same.embedding_b.latency_ms) / 2.0
                )
                total_latencies.append(res_same.total_latency_ms)

        res_diff = match_image_pair(
            img_a, img_b_diff, detector, recognizer, target_size=target_size, resize_mode=resize_mode
        )
        if res_diff.status == "OK":
            diff_sim = res_diff.cosine_similarity

        d_avg, d_med, d_p95, d_std = _stats(det_latencies) if det_latencies else (0.0, 0.0, 0.0, 0.0)
        r_avg, r_med, r_p95, r_std = _stats(rec_latencies) if rec_latencies else (0.0, 0.0, 0.0, 0.0)
        t_avg, t_med, t_p95, t_std = _stats(total_latencies) if total_latencies else (0.0, 0.0, 0.0, 0.0)

        res_results.append(
            ResolutionBenchmark(
                target_resolution=res_label,
                resize_mode=resize_mode,
                actual_input_a=input_a_str,
                actual_input_b=input_b_str,
                warmup_runs=warmup_runs,
                measured_runs=measured_runs,
                detection_avg_ms=round(d_avg, 2),
                detection_median_ms=round(d_med, 2),
                detection_p95_ms=round(d_p95, 2),
                detection_std_ms=round(d_std, 2),
                recognition_avg_ms=round(r_avg, 2),
                recognition_median_ms=round(r_med, 2),
                recognition_p95_ms=round(r_p95, 2),
                recognition_std_ms=round(r_std, 2),
                pair_total_avg_ms=round(t_avg, 2),
                pair_total_median_ms=round(t_med, 2),
                pair_total_p95_ms=round(t_p95, 2),
                pair_total_std_ms=round(t_std, 2),
                same_person_similarity=round(same_sim, 4) if same_sim is not None else None,
                diff_person_similarity=round(diff_sim, 4) if diff_sim is not None else None,
                rss_during_infer_mb=round(_rss_mb(), 2),
            )
        )

    # Standalone quality & quality-gated pair benchmark at 640x640
    det_a_640 = detector.detect(img_a, target_size=(640, 640), resize_mode=resize_mode)
    for _ in range(warmup_runs):
        assessor.assess(img_a, det_a_640)
        match_image_pair(
            img_a, img_b_same, detector, recognizer, target_size=(640, 640), resize_mode=resize_mode, quality_assessor=assessor
        )

    qual_latencies: list[float] = []
    qual_pair_latencies: list[float] = []
    for _ in range(measured_runs):
        q_res = assessor.assess(img_a, det_a_640)
        qual_latencies.append(q_res.latency_ms)
        qp_res = match_image_pair(
            img_a, img_b_same, detector, recognizer, target_size=(640, 640), resize_mode=resize_mode, quality_assessor=assessor
        )
        qual_pair_latencies.append(qp_res.total_latency_ms)

    q_avg, q_med, q_p95, q_std = _stats(qual_latencies)
    qp_avg, qp_med, qp_p95, qp_std = _stats(qual_pair_latencies)

    return {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "opencv": cv2.__version__,
            "opencv_threads": cv2.getNumThreads(),
            "numpy": np.__version__,
            "cuda_devices": cv2.cuda.getCudaEnabledDeviceCount(),
        },
        "images": {
            "person_a_1": f"{img_a.shape[1]}x{img_a.shape[0]}",
            "person_a_2": f"{img_b_same.shape[1]}x{img_b_same.shape[0]}",
            "person_b_1": f"{img_b_diff.shape[1]}x{img_b_diff.shape[0]}",
        },
        "model_loading": {
            "yunet_load_ms": round(yunet_load_ms, 2),
            "sface_load_ms": round(sface_load_ms, 2),
            "rss_before_mb": round(rss_before_mb, 2),
            "rss_after_yunet_mb": round(rss_after_yunet_mb, 2),
            "rss_after_sface_mb": round(rss_after_sface_mb, 2),
        },
        "resolutions": [asdict(r) for r in res_results],
        "quality_640x640": {
            "standalone_avg_ms": round(q_avg, 3),
            "standalone_median_ms": round(q_med, 3),
            "standalone_p95_ms": round(q_p95, 3),
            "standalone_std_ms": round(q_std, 3),
            "pair_with_quality_avg_ms": round(qp_avg, 2),
            "pair_with_quality_median_ms": round(qp_med, 2),
            "pair_with_quality_p95_ms": round(qp_p95, 2),
            "pair_with_quality_std_ms": round(qp_std, 2),
            "rss_after_quality_mb": round(_rss_mb(), 2),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="CPU-first YuNet + SFace benchmark")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--runs", type=int, default=100)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument(
        "--resize-mode",
        choices=("aspect_dynamic", "letterbox", "squash"),
        default="aspect_dynamic",
    )
    args = parser.parse_args()

    report = run_cpu_benchmark(
        resize_mode=args.resize_mode,
        warmup_runs=args.warmup,
        measured_runs=args.runs,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
