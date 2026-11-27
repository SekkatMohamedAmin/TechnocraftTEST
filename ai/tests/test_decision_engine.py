"""Decision engine rules (spec section 11)."""

from __future__ import annotations

import pytest

from ai.pipeline.decision_engine import DecisionInputs, DecisionPolicy, decide

POLICY = DecisionPolicy(match_threshold=0.4, liveness_threshold=0.5, minimum_quality=0.5)


@pytest.mark.parametrize(
    ("inputs", "decision", "reason"),
    [
        (DecisionInputs(0.8, 0.9, 1.0), "PASS", "MATCH"),
        (DecisionInputs(0.4, 0.5, 0.5), "PASS", "MATCH"),  # thresholds are inclusive
        (DecisionInputs(0.39, 0.9, 1.0), "FAIL", "FACE_MISMATCH"),
        (DecisionInputs(0.8, 0.49, 1.0), "FAIL", "LIVENESS_FAIL"),
        (DecisionInputs(0.8, 0.9, 0.0), "RETRY", "LOW_QUALITY"),
        (DecisionInputs(0.8, 0.9, None), "RETRY", "LOW_QUALITY"),
        (DecisionInputs(0.8, None, 1.0), "RETRY", "LIVENESS_NOT_MEASURABLE"),
        (DecisionInputs(None, 0.9, 1.0), "RETRY", "MATCH_NOT_MEASURABLE"),
        (DecisionInputs(0.8, 0.9, 1.0, blocking_reasons=["ID_NO_FACE"]), "RETRY", "ID_NO_FACE"),
        # A failed liveness gate beats everything, even a perfect match.
        (DecisionInputs(0.99, 0.99, 1.0, ["ID_NO_FACE"], ["CHALLENGE_UNEXPECTED_TURN"]), "FAIL",
         "LIVENESS_FAIL:CHALLENGE_UNEXPECTED_TURN"),
        # Liveness is checked before the match: a spoof of the right person still fails as liveness.
        (DecisionInputs(0.99, 0.1, 1.0), "FAIL", "LIVENESS_FAIL"),
    ],
)
def test_decision_rules(inputs, decision, reason) -> None:
    result = decide(inputs, POLICY)
    assert (result.decision, result.reason) == (decision, reason)


def test_output_matches_spec_shape_and_flags_uncalibrated() -> None:
    out = decide(DecisionInputs(0.97, 0.98, 0.94), DecisionPolicy()).to_dict()
    assert {"decision", "face_similarity", "liveness_score", "quality_score", "reason"} <= set(out)
    assert out["thresholds_calibrated"] is False
    assert out["thresholds"] == {"match": 0.363, "liveness": 0.5, "quality": 0.5}


def test_policy_rejects_out_of_range_thresholds() -> None:
    with pytest.raises(ValueError):
        DecisionPolicy(match_threshold=1.5)
