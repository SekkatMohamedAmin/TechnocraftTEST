"""Face detection and landmark extraction using OpenCV YuNet (CPU)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

import cv2
import numpy as np

ResizeMode = Literal["aspect_dynamic", "letterbox", "squash"]


@dataclass(frozen=True)
class DetectedFace:
    """Single detected face with bounding box, 5-point landmarks, and raw YuNet row."""

    bbox: tuple[float, float, float, float]  # (x, y, w, h) in original image coords
    score: float
    landmarks_5pt: np.ndarray  # shape (5, 2)
    raw_row: np.ndarray  # shape (15,) for cv2.FaceRecognizerSF.alignCrop


@dataclass(frozen=True)
class DetectionResult:
    """Structured output from FaceDetector.detect()."""

    status: str  # "OK" | "NO_FACE" | "MULTIPLE_FACES" | "INVALID_IMAGE" | "ERROR"
    face_count: int
    faces: list[DetectedFace]
    selected_face: Optional[DetectedFace]
    input_size: tuple[int, int]
    resize_mode: str
    latency_ms: float
    error: Optional[str] = None


def validate_bgr_image(image: object) -> Optional[str]:
    """Return an error string if image is not a valid non-empty 3-channel uint8 BGR array."""
    if not isinstance(image, np.ndarray):
        return f"Expected numpy.ndarray, got {type(image).__name__}"
    if image.ndim != 3 or image.shape[2] != 3:
        return f"Expected 3-channel BGR image (H, W, 3), got shape {image.shape}"
    if image.dtype != np.uint8:
        return f"Expected uint8 image dtype, got {image.dtype}"
    if image.shape[0] == 0 or image.shape[1] == 0:
        return f"Image has zero dimension: {image.shape}"
    return None


def load_image(image_path: str | Path) -> tuple[Optional[np.ndarray], Optional[str]]:
    """Load a BGR image from disk with explicit error reporting."""
    path = Path(image_path)
    if not path.is_file():
        return None, f"Image file not found: {path}"
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        return None, f"Failed to decode image file: {path}"
    err = validate_bgr_image(image)
    if err is not None:
        return None, err
    return image, None


def preprocess_for_detection(
    image: np.ndarray,
    target_size: Optional[tuple[int, int]],
    resize_mode: ResizeMode = "aspect_dynamic",
) -> tuple[np.ndarray, tuple[int, int], float, float]:
    """Resize image for YuNet while tracking exact (scale_x, scale_y) back to original coords."""
    orig_h, orig_w = image.shape[:2]
    if target_size is None:
        return image, (orig_w, orig_h), 1.0, 1.0

    tw, th = int(target_size[0]), int(target_size[1])
    if tw <= 0 or th <= 0:
        raise ValueError(f"Invalid target_size: {target_size}")

    if resize_mode == "squash":
        interp = cv2.INTER_AREA if (tw < orig_w or th < orig_h) else cv2.INTER_LINEAR
        resized = cv2.resize(image, (tw, th), interpolation=interp)
        return resized, (tw, th), tw / float(orig_w), th / float(orig_h)

    scale = min(tw / float(orig_w), th / float(orig_h))
    nw = max(1, int(round(orig_w * scale)))
    nh = max(1, int(round(orig_h * scale)))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
    resized = cv2.resize(image, (nw, nh), interpolation=interp)
    actual_sx = nw / float(orig_w)
    actual_sy = nh / float(orig_h)

    if resize_mode == "aspect_dynamic":
        return resized, (nw, nh), actual_sx, actual_sy

    if resize_mode == "letterbox":
        canvas = np.zeros((th, tw, 3), dtype=np.uint8)
        canvas[:nh, :nw] = resized
        return canvas, (tw, th), actual_sx, actual_sy

    raise ValueError(f"Unsupported resize_mode: {resize_mode}")


class FaceDetector:
    """CPU-only OpenCV YuNet face detector."""

    def __init__(
        self,
        model_path: str | Path,
        score_threshold: float = 0.9,
        nms_threshold: float = 0.3,
        top_k: int = 5000,
    ) -> None:
        path = Path(model_path)
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(f"Invalid or missing YuNet model file: {path}")

        self.model_path = path
        self.score_threshold = score_threshold
        self._detector = cv2.FaceDetectorYN.create(
            model=str(path),
            config="",
            input_size=(320, 320),
            score_threshold=score_threshold,
            nms_threshold=nms_threshold,
            top_k=top_k,
            backend_id=cv2.dnn.DNN_BACKEND_OPENCV,
            target_id=cv2.dnn.DNN_TARGET_CPU,
        )

    def detect(
        self,
        image: np.ndarray,
        target_size: Optional[tuple[int, int]] = None,
        resize_mode: ResizeMode = "aspect_dynamic",
    ) -> DetectionResult:
        """Detect faces in a BGR image; never silently selects an arbitrary face."""
        err = validate_bgr_image(image)
        if err is not None:
            return DetectionResult(
                status="INVALID_IMAGE",
                face_count=0,
                faces=[],
                selected_face=None,
                input_size=(0, 0),
                resize_mode=resize_mode,
                latency_ms=0.0,
                error=err,
            )

        try:
            infer_img, input_size, scale_x, scale_y = preprocess_for_detection(
                image, target_size, resize_mode=resize_mode
            )
        except ValueError as exc:
            return DetectionResult(
                status="INVALID_IMAGE",
                face_count=0,
                faces=[],
                selected_face=None,
                input_size=(0, 0),
                resize_mode=resize_mode,
                latency_ms=0.0,
                error=str(exc),
            )

        t0 = time.perf_counter()
        try:
            self._detector.setInputSize(input_size)
            _, raw_faces = self._detector.detect(infer_img)
        except cv2.error as exc:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return DetectionResult(
                status="ERROR",
                face_count=0,
                faces=[],
                selected_face=None,
                input_size=input_size,
                resize_mode=resize_mode,
                latency_ms=latency_ms,
                error=f"OpenCV YuNet inference error: {exc}",
            )
        latency_ms = (time.perf_counter() - t0) * 1000.0

        if raw_faces is None or len(raw_faces) == 0:
            return DetectionResult(
                status="NO_FACE",
                face_count=0,
                faces=[],
                selected_face=None,
                input_size=input_size,
                resize_mode=resize_mode,
                latency_ms=latency_ms,
                error="No face detected in image.",
            )

        faces: list[DetectedFace] = []
        for row in raw_faces:
            rescaled = row.astype(np.float32).copy()
            if scale_x != 1.0 or scale_y != 1.0:
                rescaled[0:14:2] /= scale_x
                rescaled[1:14:2] /= scale_y
            bbox = (
                float(rescaled[0]),
                float(rescaled[1]),
                float(rescaled[2]),
                float(rescaled[3]),
            )
            landmarks = rescaled[4:14].reshape(5, 2).copy()
            score = float(rescaled[14])
            faces.append(
                DetectedFace(
                    bbox=bbox,
                    score=score,
                    landmarks_5pt=landmarks,
                    raw_row=rescaled,
                )
            )

        if len(faces) > 1:
            return DetectionResult(
                status="MULTIPLE_FACES",
                face_count=len(faces),
                faces=faces,
                selected_face=None,
                input_size=input_size,
                resize_mode=resize_mode,
                latency_ms=latency_ms,
                error=f"Expected 1 face, detected {len(faces)} faces.",
            )

        return DetectionResult(
            status="OK",
            face_count=1,
            faces=faces,
            selected_face=faces[0],
            input_size=input_size,
            resize_mode=resize_mode,
            latency_ms=latency_ms,
            error=None,
        )
