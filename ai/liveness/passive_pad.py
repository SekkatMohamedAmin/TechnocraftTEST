"""Passive presentation-attack detection (PAD) with MiniFASNet (DEC-018, demo use only).

Models: MiniFASNetV2 (crop scale 2.7) + MiniFASNetV1SE (crop scale 4.0), ONNX exports from
`yakhyo/face-anti-spoofing` (Apache-2.0 code; training-data provenance undocumented -> KI-08,
accepted by the team for a non-commercial hackathon demo only). Run on CPU via OpenCV DNN.

Preprocessing follows the reference implementation: enlarge the face box by the model's crop
scale (clamped to the image), resize to 80x80, raw BGR float32 in [0, 255], NCHW. Output is a
3-class softmax; class index 1 is "live" (0 and 2 are attack classes). The two models are
averaged (ensemble, as in Silent-Face-Anti-Spoofing) and the live probability is the score.

This is NOT validated on our population or capture conditions; thresholds are uncalibrated.
"""

from __future__ import annotations

import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

import cv2
import numpy as np

from ai.detection.face_detector import DetectedFace, validate_bgr_image

LIVE_CLASS_INDEX = 1
INPUT_SIZE = 80
DEFAULT_MODELS: tuple[tuple[str, float], ...] = (
    ("MiniFASNetV2.onnx", 2.7),
    ("MiniFASNetV1SE.onnx", 4.0),
)


@dataclass(frozen=True)
class PadFrameScore:
    live_score: float  # ensemble probability of the live class, [0, 1]
    model_scores: dict[str, float]  # per-model live probability
    latency_ms: float


@dataclass(frozen=True)
class PadResult:
    status: str  # "OK" | "NO_FRAMES" | "ERROR"
    live_score: Optional[float]  # median over frames
    frame_scores: list[float]
    model: str
    latency_ms: float
    error: Optional[str] = None


def crop_for_pad(image: np.ndarray, bbox_xywh: Sequence[float], scale: float, size: int = INPUT_SIZE) -> np.ndarray:
    """Enlarge the face box by `scale` around its centre (clamped to the image) and resize."""
    src_h, src_w = image.shape[:2]
    x, y, w, h = (float(v) for v in bbox_xywh)
    if w <= 0 or h <= 0:
        raise ValueError("Face box must have positive width and height.")
    # Port of Silent-Face-Anti-Spoofing `_get_new_box`: the enlarged box keeps its size and is
    # SHIFTED back inside the image (not clamped), so the crop keeps the training aspect ratio.
    s = min((src_h - 1) / h, (src_w - 1) / w, scale)
    new_w, new_h = w * s, h * s
    cx, cy = x + w / 2.0, y + h / 2.0
    left, top = cx - new_w / 2.0, cy - new_h / 2.0
    right, bottom = cx + new_w / 2.0, cy + new_h / 2.0
    if left < 0:
        right -= left
        left = 0.0
    if top < 0:
        bottom -= top
        top = 0.0
    if right > src_w - 1:
        left -= right - src_w + 1
        right = float(src_w - 1)
    if bottom > src_h - 1:
        top -= bottom - src_h + 1
        bottom = float(src_h - 1)
    x1, y1, x2, y2 = max(0, int(left)), max(0, int(top)), int(right), int(bottom)
    if x2 <= x1 or y2 <= y1:
        raise ValueError("Face box lies outside the image.")
    return cv2.resize(image[y1 : y2 + 1, x1 : x2 + 1], (size, size))


def _softmax(logits: np.ndarray) -> np.ndarray:
    z = logits - np.max(logits, axis=1, keepdims=True)
    e = np.exp(z)
    return e / np.sum(e, axis=1, keepdims=True)


class PassiveAntiSpoofing:
    """CPU MiniFASNet ensemble. Load once per process; not thread-safe (call under a lock)."""

    model_name = "minifasnet_v2_v1se"

    def __init__(self, model_dir: str | Path, models: Sequence[tuple[str, float]] = DEFAULT_MODELS) -> None:
        self._nets: list[tuple[str, cv2.dnn.Net, float]] = []
        for filename, scale in models:
            path = Path(model_dir) / filename
            if not path.is_file() or path.stat().st_size == 0:
                raise FileNotFoundError(f"Missing anti-spoofing model file: {path.name}")
            self._nets.append((path.stem, cv2.dnn.readNetFromONNX(str(path)), float(scale)))

    def score_frame(self, image: np.ndarray, face: DetectedFace) -> PadFrameScore:
        err = validate_bgr_image(image)
        if err is not None:
            raise ValueError(err)
        t0 = time.perf_counter()
        per_model: dict[str, float] = {}
        probs: list[np.ndarray] = []
        for name, net, scale in self._nets:
            crop = crop_for_pad(image, face.bbox, scale)
            blob = np.transpose(crop.astype(np.float32), (2, 0, 1))[np.newaxis, ...]
            net.setInput(blob)
            p = _softmax(np.asarray(net.forward(), dtype=np.float64).reshape(1, -1))
            if p.shape[1] <= LIVE_CLASS_INDEX:
                raise ValueError(f"Unexpected anti-spoofing output shape {p.shape}")
            probs.append(p)
            per_model[name] = round(float(p[0, LIVE_CLASS_INDEX]), 5)
        live = float(np.mean([p[0, LIVE_CLASS_INDEX] for p in probs]))
        return PadFrameScore(round(live, 5), per_model, round((time.perf_counter() - t0) * 1000.0, 3))

    def score_frames(self, frames: Sequence[tuple[np.ndarray, DetectedFace]]) -> PadResult:
        """Median ensemble live score over several frames (robust to a single bad frame)."""
        t0 = time.perf_counter()
        if not frames:
            return PadResult("NO_FRAMES", None, [], self.model_name, 0.0, "No frames to score.")
        try:
            scores = [self.score_frame(img, face).live_score for img, face in frames]
        except (ValueError, cv2.error) as exc:
            return PadResult(
                "ERROR", None, [], self.model_name, round((time.perf_counter() - t0) * 1000.0, 3),
                f"{type(exc).__name__}: {exc}",
            )
        return PadResult(
            "OK",
            round(float(statistics.median(scores)), 5),
            scores,
            self.model_name,
            round((time.perf_counter() - t0) * 1000.0, 3),
        )
