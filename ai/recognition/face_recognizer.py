"""Face alignment and embedding extraction using OpenCV SFace (CPU)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from ai.detection.face_detector import validate_bgr_image


@dataclass(frozen=True)
class EmbeddingResult:
    """Structured output from FaceRecognizer.extract_embedding()."""

    status: str  # "OK" | "INVALID_INPUT" | "ERROR"
    embedding: Optional[np.ndarray]
    aligned_shape: Optional[tuple[int, int, int]]
    latency_ms: float
    error: Optional[str] = None


class FaceRecognizer:
    """CPU-only OpenCV SFace face aligner and embedding extractor."""

    def __init__(self, model_path: str | Path) -> None:
        path = Path(model_path)
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(f"Invalid or missing SFace model file: {path}")

        self.model_path = path
        self._recognizer = cv2.FaceRecognizerSF.create(
            model=str(path),
            config="",
            backend_id=cv2.dnn.DNN_BACKEND_OPENCV,
            target_id=cv2.dnn.DNN_TARGET_CPU,
        )

    def extract_embedding(
        self,
        image: np.ndarray,
        face_row: np.ndarray,
    ) -> EmbeddingResult:
        """Align face using YuNet raw_row and extract L2-normalized 128-D SFace embedding."""
        err = validate_bgr_image(image)
        if err is not None:
            return EmbeddingResult(
                status="INVALID_INPUT",
                embedding=None,
                aligned_shape=None,
                latency_ms=0.0,
                error=err,
            )

        if not isinstance(face_row, np.ndarray) or face_row.ndim != 1 or face_row.shape[0] < 14:
            return EmbeddingResult(
                status="INVALID_INPUT",
                embedding=None,
                aligned_shape=None,
                latency_ms=0.0,
                error="face_row must be a 1-D numpy array with at least 14 elements.",
            )

        t0 = time.perf_counter()
        try:
            aligned = self._recognizer.alignCrop(image, face_row)
            raw_feat = self._recognizer.feature(aligned)
        except cv2.error as exc:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return EmbeddingResult(
                status="ERROR",
                embedding=None,
                aligned_shape=None,
                latency_ms=latency_ms,
                error=f"OpenCV SFace inference error: {exc}",
            )
        latency_ms = (time.perf_counter() - t0) * 1000.0

        vec = np.asarray(raw_feat, dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vec))
        if norm == 0.0 or not np.isfinite(norm):
            return EmbeddingResult(
                status="ERROR",
                embedding=None,
                aligned_shape=aligned.shape,
                latency_ms=latency_ms,
                error="SFace returned a zero or non-finite embedding vector.",
            )

        normalized = vec / norm
        return EmbeddingResult(
            status="OK",
            embedding=normalized,
            aligned_shape=aligned.shape,
            latency_ms=latency_ms,
            error=None,
        )
