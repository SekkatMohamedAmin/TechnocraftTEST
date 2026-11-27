"""Cosine similarity calculation for face embeddings."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass(frozen=True)
class SimilarityResult:
    """Structured output from compare_embeddings()."""

    status: str  # "OK" | "INVALID_INPUT"
    cosine_similarity: Optional[float]
    latency_ms: float
    error: Optional[str] = None


def cosine_similarity(emb_a: np.ndarray, emb_b: np.ndarray) -> float:
    """Compute cosine similarity between two 1-D embedding vectors."""
    if not isinstance(emb_a, np.ndarray) or not isinstance(emb_b, np.ndarray):
        raise TypeError("Embeddings must be numpy.ndarray instances.")
    if not (np.issubdtype(emb_a.dtype, np.number) and np.issubdtype(emb_b.dtype, np.number)):
        raise TypeError(f"Embeddings must have numeric dtype, got {emb_a.dtype} and {emb_b.dtype}.")
    if emb_a.ndim != 1 or emb_b.ndim != 1:
        raise ValueError(f"Embeddings must be 1-D vectors, got shapes {emb_a.shape} and {emb_b.shape}.")
    if emb_a.shape != emb_b.shape:
        raise ValueError(f"Embedding shape mismatch: {emb_a.shape} vs {emb_b.shape}.")
    if emb_a.size == 0:
        raise ValueError("Embeddings must not be empty.")

    a = emb_a.astype(np.float64, copy=False)
    b = emb_b.astype(np.float64, copy=False)
    if not (np.all(np.isfinite(a)) and np.all(np.isfinite(b))):
        raise ValueError("Embeddings contain NaN or Inf values.")

    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a == 0.0 or norm_b == 0.0:
        raise ValueError("Embeddings must have non-zero norm.")

    sim = float(np.dot(a, b) / (norm_a * norm_b))
    return float(np.clip(sim, -1.0, 1.0))


def compare_embeddings(emb_a: np.ndarray, emb_b: np.ndarray) -> SimilarityResult:
    """Safely compare two embeddings and return a structured SimilarityResult."""
    t0 = time.perf_counter()
    try:
        score = cosine_similarity(emb_a, emb_b)
    except (TypeError, ValueError) as exc:
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return SimilarityResult(
            status="INVALID_INPUT",
            cosine_similarity=None,
            latency_ms=latency_ms,
            error=str(exc),
        )
    latency_ms = (time.perf_counter() - t0) * 1000.0
    return SimilarityResult(
        status="OK",
        cosine_similarity=score,
        latency_ms=latency_ms,
        error=None,
    )
