"""Milestone 1/2A face-matching experiment with optional quality assessment gate."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

import numpy as np

from ai.detection.face_detector import DetectionResult, FaceDetector, ResizeMode
from ai.matching.similarity import SimilarityResult, compare_embeddings
from ai.quality.quality_assessor import QualityAssessor, QualityResult
from ai.recognition.face_recognizer import EmbeddingResult, FaceRecognizer


@dataclass(frozen=True)
class PairMatchResult:
    """Structured result for a two-image face-matching experiment (no identity threshold)."""

    status: str  # "OK" | "DETECTION_FAILED" | "QUALITY_REJECTED" | "RECOGNITION_FAILED" | "MATCHING_FAILED"
    cosine_similarity: Optional[float]
    detection_a: DetectionResult
    detection_b: DetectionResult
    embedding_a: Optional[EmbeddingResult]
    embedding_b: Optional[EmbeddingResult]
    similarity: Optional[SimilarityResult]
    total_latency_ms: float
    error: Optional[str] = None
    quality_a: Optional[QualityResult] = None
    quality_b: Optional[QualityResult] = None


def match_image_pair(
    image_a: np.ndarray,
    image_b: np.ndarray,
    detector: FaceDetector,
    recognizer: FaceRecognizer,
    target_size: Optional[tuple[int, int]] = None,
    resize_mode: ResizeMode = "aspect_dynamic",
    quality_assessor: Optional[QualityAssessor] = None,
    allow_unacceptable_quality: bool = False,
) -> PairMatchResult:
    """Run detection -> optional quality check -> alignment/embedding -> cosine similarity."""
    t0 = time.perf_counter()

    det_a = detector.detect(image_a, target_size=target_size, resize_mode=resize_mode)
    det_b = detector.detect(image_b, target_size=target_size, resize_mode=resize_mode)

    if det_a.status != "OK" or det_a.selected_face is None:
        return PairMatchResult(
            status="DETECTION_FAILED",
            cosine_similarity=None,
            detection_a=det_a,
            detection_b=det_b,
            embedding_a=None,
            embedding_b=None,
            similarity=None,
            total_latency_ms=(time.perf_counter() - t0) * 1000.0,
            error=f"Image A detection failed ({det_a.status}): {det_a.error}",
        )

    if det_b.status != "OK" or det_b.selected_face is None:
        return PairMatchResult(
            status="DETECTION_FAILED",
            cosine_similarity=None,
            detection_a=det_a,
            detection_b=det_b,
            embedding_a=None,
            embedding_b=None,
            similarity=None,
            total_latency_ms=(time.perf_counter() - t0) * 1000.0,
            error=f"Image B detection failed ({det_b.status}): {det_b.error}",
        )

    qual_a: Optional[QualityResult] = None
    qual_b: Optional[QualityResult] = None
    if quality_assessor is not None:
        qual_a = quality_assessor.assess(image_a, det_a)
        qual_b = quality_assessor.assess(image_b, det_b)
        if not allow_unacceptable_quality and (
            qual_a.decision == "RETAKE_REQUIRED" or qual_b.decision == "RETAKE_REQUIRED"
        ):
            return PairMatchResult(
                status="QUALITY_REJECTED",
                cosine_similarity=None,
                detection_a=det_a,
                detection_b=det_b,
                embedding_a=None,
                embedding_b=None,
                similarity=None,
                total_latency_ms=(time.perf_counter() - t0) * 1000.0,
                error="Image quality unacceptable; retake required before recognition.",
                quality_a=qual_a,
                quality_b=qual_b,
            )

    emb_a = recognizer.extract_embedding(image_a, det_a.selected_face.raw_row)
    if emb_a.status != "OK" or emb_a.embedding is None:
        return PairMatchResult(
            status="RECOGNITION_FAILED",
            cosine_similarity=None,
            detection_a=det_a,
            detection_b=det_b,
            embedding_a=emb_a,
            embedding_b=None,
            similarity=None,
            total_latency_ms=(time.perf_counter() - t0) * 1000.0,
            error=f"Image A embedding failed ({emb_a.status}): {emb_a.error}",
            quality_a=qual_a,
            quality_b=qual_b,
        )

    emb_b = recognizer.extract_embedding(image_b, det_b.selected_face.raw_row)
    if emb_b.status != "OK" or emb_b.embedding is None:
        return PairMatchResult(
            status="RECOGNITION_FAILED",
            cosine_similarity=None,
            detection_a=det_a,
            detection_b=det_b,
            embedding_a=emb_a,
            embedding_b=emb_b,
            similarity=None,
            total_latency_ms=(time.perf_counter() - t0) * 1000.0,
            error=f"Image B embedding failed ({emb_b.status}): {emb_b.error}",
            quality_a=qual_a,
            quality_b=qual_b,
        )

    sim = compare_embeddings(emb_a.embedding, emb_b.embedding)
    total_ms = (time.perf_counter() - t0) * 1000.0
    if sim.status != "OK" or sim.cosine_similarity is None:
        return PairMatchResult(
            status="MATCHING_FAILED",
            cosine_similarity=None,
            detection_a=det_a,
            detection_b=det_b,
            embedding_a=emb_a,
            embedding_b=emb_b,
            similarity=sim,
            total_latency_ms=total_ms,
            error=f"Similarity failed: {sim.error}",
            quality_a=qual_a,
            quality_b=qual_b,
        )

    return PairMatchResult(
        status="OK",
        cosine_similarity=sim.cosine_similarity,
        detection_a=det_a,
        detection_b=det_b,
        embedding_a=emb_a,
        embedding_b=emb_b,
        similarity=sim,
        total_latency_ms=total_ms,
        error=None,
        quality_a=qual_a,
        quality_b=qual_b,
    )
