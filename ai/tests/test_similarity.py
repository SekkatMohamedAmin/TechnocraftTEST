"""Tests for cosine similarity module."""

from __future__ import annotations

import numpy as np
import pytest

from ai.matching.similarity import compare_embeddings, cosine_similarity


def test_cosine_similarity_correctness() -> None:
    v1 = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    v2 = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    v_orth = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    v_opp = np.array([-1.0, 0.0, 0.0], dtype=np.float32)

    assert np.isclose(cosine_similarity(v1, v2), 1.0)
    assert np.isclose(cosine_similarity(v1, v_orth), 0.0)
    assert np.isclose(cosine_similarity(v1, v_opp), -1.0)


def test_cosine_similarity_validation() -> None:
    v1 = np.array([1.0, 2.0], dtype=np.float32)
    v_zero = np.array([0.0, 0.0], dtype=np.float32)
    v_diff = np.array([1.0, 2.0, 3.0], dtype=np.float32)

    with pytest.raises(ValueError):
        cosine_similarity(v1, v_zero)
    with pytest.raises(ValueError):
        cosine_similarity(v1, v_diff)

    res = compare_embeddings(v1, v_diff)
    assert res.status == "INVALID_INPUT"
    assert res.cosine_similarity is None


def test_cosine_similarity_numerical_edge_cases() -> None:
    # Scale invariance: [3, 4] and [6, 8] are collinear -> 1.0
    assert np.isclose(
        cosine_similarity(np.array([3.0, 4.0]), np.array([6.0, 8.0])),
        1.0,
    )
    # Known 45-degree angle -> 1 / sqrt(2)
    assert np.isclose(
        cosine_similarity(np.array([1.0, 0.0]), np.array([1.0, 1.0])),
        1.0 / np.sqrt(2.0),
    )

    with pytest.raises(ValueError):
        cosine_similarity(np.array([1.0, np.nan]), np.array([1.0, 0.0]))
    with pytest.raises(ValueError):
        cosine_similarity(np.array([1.0, np.inf]), np.array([1.0, 0.0]))
    with pytest.raises(TypeError):
        cosine_similarity(np.array([True, False]), np.array([True, False]))
