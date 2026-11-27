"""Behaviour tests for the active head-turn challenge (weak liveness, not PAD).

Sequence logic is exercised end-to-end through the REAL streaming decoder on
short synthetic MJPG videos, with stub detector / recognizer / quality
assessor returning controlled landmarks per sampled frame. No real head-turn
recording is available, so the positive path is only verified with stubs.
"""

from __future__ import annotations

import random
from pathlib import Path

import cv2
import numpy as np
import pytest

from ai.detection.face_detector import DetectedFace, DetectionResult, FaceDetector, load_image
from ai.liveness import (
    ActiveChallengeConfig,
    evaluate_active_challenge,
    generate_challenge,
    validate_challenge_sequence,
)
from ai.liveness.active_challenge import (
    classify_pose,
    collapse_pose_segments,
    compute_yaw_ratio,
    match_challenge_sequence,
)
from ai.quality.quality_assessor import QualityResult
from ai.recognition.face_recognizer import EmbeddingResult, FaceRecognizer

_REPO_ROOT = Path(__file__).resolve().parents[2]
_YUNET_PATH = _REPO_ROOT / "ai" / "models" / "face_detection_yunet_2023mar.onnx"
_SFACE_PATH = _REPO_ROOT / "ai" / "models" / "face_recognition_sface_2021dec.onnx"
_PERSON_A_1 = _REPO_ROOT / "data" / "synthetic" / "person_a_1.jpg"

_FPS = 30.0
_FRAMES_PER_SAMPLE = 3  # 30 fps * 0.1 s default sampling interval

# Yaw ratios used by the stub script.
_YAW = {"C": 0.0, "L": -0.35, "R": 0.35, "A": 0.14}  # A = ambiguous band


# ---------------------------------------------------------------------------
# Helpers / stubs
# ---------------------------------------------------------------------------


def _write_video(path: Path, n_frames: int, size: int = 320) -> Path:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), _FPS, (size, size))
    assert writer.isOpened()
    try:
        for i in range(n_frames):
            frame = np.full((size, size, 3), 100 + (i % 50), dtype=np.uint8)
            writer.write(frame)
    finally:
        writer.release()
    return path


def _face(yaw: float, identity: int) -> DetectedFace:
    # YuNet order: 0=right_eye, 1=left_eye, 2=nose, 3=right_mouth, 4=left_mouth. IOD = 60 px.
    lm = np.array(
        [[130.0, 140.0], [190.0, 140.0], [160.0 + yaw * 60.0, 170.0], [135.0, 200.0], [185.0, 200.0]],
        dtype=np.float32,
    )
    raw = np.zeros(16, dtype=np.float32)
    raw[0:4] = [100.0, 100.0, 120.0, 140.0]
    raw[4:14] = lm.reshape(-1)
    raw[14] = 0.95
    raw[15] = float(identity)  # test-only channel read by the stub recognizer
    return DetectedFace(bbox=(100.0, 100.0, 120.0, 140.0), score=0.95, landmarks_5pt=lm, raw_row=raw)


class ScriptedDetector:
    """Returns one scripted detection per call (one call per sampled frame).

    Tokens: "C"/"L"/"R"/"A" (+ optional ":<identity>"), "NONE", "MULTI", "BAD" (quality retake).
    After the script is exhausted the last token repeats.
    """

    def __init__(self, script: list[str]) -> None:
        self.script = script
        self.calls = 0

    def detect(self, image: np.ndarray, target_size=None, resize_mode="aspect_dynamic") -> DetectionResult:
        tok = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        pose, _, ident = tok.partition(":")
        identity = int(ident) if ident else 0
        if pose == "NONE":
            return DetectionResult("NO_FACE", 0, [], None, (320, 320), resize_mode, 0.1, "no face")
        if pose == "MULTI":
            faces = [_face(0.0, 0), _face(0.0, 1)]
            return DetectionResult("MULTIPLE_FACES", 2, faces, None, (320, 320), resize_mode, 0.1, "2 faces")
        if pose == "ERR":
            return DetectionResult("ERROR", 0, [], None, (320, 320), resize_mode, 0.1, "boom")
        yaw = _YAW["C"] if pose == "BAD" else _YAW[pose]
        f = _face(yaw, identity)
        if pose == "BAD":
            f.raw_row[15] = -1.0  # marker for stub quality assessor
        return DetectionResult("OK", 1, [f], f, (320, 320), resize_mode, 0.1, None)


class StubQuality:
    def assess(self, image: np.ndarray, detection: DetectionResult) -> QualityResult:
        face = detection.selected_face
        bad = face is None or face.raw_row[15] < 0
        return QualityResult(
            decision="RETAKE_REQUIRED" if bad else "ACCEPTABLE", metrics={}, reasons=[], latency_ms=0.0
        )


class StubRecognizer:
    """Maps identity id -> orthogonal unit vector (cosine 1.0 same id, 0.0 different)."""

    def extract_embedding(self, image: np.ndarray, face_row: np.ndarray) -> EmbeddingResult:
        ident = max(0, int(face_row[15]))
        v = np.zeros(128, dtype=np.float32)
        v[ident % 128] = 1.0
        return EmbeddingResult("OK", v, (112, 112, 3), 0.1)


def _expand(spec: list[tuple[str, int]]) -> list[str]:
    out: list[str] = []
    for tok, n in spec:
        out.extend([tok] * n)
    return out


def _run(
    tmp_path: Path,
    script: list[str],
    expected: list[str],
    config: ActiveChallengeConfig = ActiveChallengeConfig(),
):
    vid = _write_video(tmp_path / "challenge.avi", len(script) * _FRAMES_PER_SAMPLE)
    det = ScriptedDetector(script)
    res = evaluate_active_challenge(
        vid, expected, detector=det, recognizer=StubRecognizer(), quality_assessor=StubQuality(), config=config
    )
    assert res.status not in ("LIVE", "SPOOF")
    return res


# Good performance of LEFT, CENTER, RIGHT, CENTER (30 samples = 3 s).
_GOOD_LCRC = _expand([("C", 6), ("A", 1), ("L", 5), ("A", 1), ("C", 5), ("R", 5), ("A", 1), ("C", 6)])


# ---------------------------------------------------------------------------
# generate_challenge
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("length", [3, 4, 5, 6])
def test_generate_challenge_rules_hold_over_many_seeds(length: int) -> None:
    rng = random.Random(1234 + length)
    seen = set()
    for _ in range(500):
        seq = generate_challenge(length, rng=rng)
        assert len(seq) == length
        assert seq[0] != "CENTER"
        assert all(a != b for a, b in zip(seq, seq[1:]))
        assert "LEFT" in seq and "RIGHT" in seq
        assert set(seq) <= {"LEFT", "RIGHT", "CENTER"}
        assert validate_challenge_sequence(seq) is None
        seen.add(tuple(seq))
    assert len(seen) > 1  # not constant


def test_generate_challenge_default_uses_system_random() -> None:
    seq = generate_challenge()
    assert len(seq) == 4 and validate_challenge_sequence(seq) is None


@pytest.mark.parametrize("bad", [0, 1, 2, 7, 10, -1])
def test_generate_challenge_rejects_invalid_length(bad: int) -> None:
    with pytest.raises(ValueError):
        generate_challenge(bad)


@pytest.mark.parametrize(
    "seq",
    [
        ["CENTER", "LEFT", "RIGHT"],
        ["LEFT", "LEFT", "RIGHT"],
        ["LEFT", "CENTER", "LEFT"],
        ["LEFT", "RIGHT"],
        ["LEFT", "UP", "RIGHT"],
        "LEFTRIGHT",
    ],
)
def test_validate_challenge_sequence_rejects_bad(seq) -> None:
    assert validate_challenge_sequence(seq) is not None


# ---------------------------------------------------------------------------
# Pure geometry / sequence helpers
# ---------------------------------------------------------------------------


def test_yaw_ratio_sign_convention_and_mirroring() -> None:
    left = _face(-0.3, 0).landmarks_5pt
    assert compute_yaw_ratio(left) == pytest.approx(-0.3, abs=1e-4)
    assert compute_yaw_ratio(left, mirrored=True) == pytest.approx(0.3, abs=1e-4)
    cfg = ActiveChallengeConfig()
    assert classify_pose(-0.3, cfg) == "LEFT"
    assert classify_pose(0.3, cfg) == "RIGHT"
    assert classify_pose(0.02, cfg) == "CENTER"
    assert classify_pose(0.14, cfg) == "AMBIGUOUS"


def test_collapse_drops_short_runs_and_ignores_ambiguous() -> None:
    labels = ["CENTER"] * 3 + ["AMBIGUOUS"] + ["LEFT"] + ["CENTER"] * 2 + ["LEFT", "AMBIGUOUS", "LEFT"]
    assert collapse_pose_segments(labels, 2) == ["CENTER", "LEFT"]


def test_match_reason_codes() -> None:
    exp = ["LEFT", "CENTER", "RIGHT", "CENTER"]
    assert match_challenge_sequence(exp, ["CENTER", "LEFT", "CENTER", "RIGHT", "CENTER"]) == []
    assert match_challenge_sequence(exp, ["LEFT", "CENTER", "RIGHT", "CENTER"]) == ["NOT_CENTERED_AT_START"]
    assert "UNEXPECTED_TURN" in match_challenge_sequence(
        exp, ["CENTER", "LEFT", "CENTER", "RIGHT", "CENTER", "LEFT"]
    )
    assert match_challenge_sequence(exp, ["CENTER", "LEFT", "CENTER"]) == ["CHALLENGE_INCOMPLETE"]
    assert match_challenge_sequence(exp, ["CENTER", "RIGHT", "CENTER", "LEFT", "CENTER"]) == [
        "CHALLENGE_SEQUENCE_MISMATCH"
    ]
    # Turns correct, but never returned to CENTER after the last turn.
    assert match_challenge_sequence(exp, ["CENTER", "LEFT", "CENTER", "RIGHT"]) == ["CHALLENGE_SEQUENCE_MISMATCH"]


# ---------------------------------------------------------------------------
# End-to-end through the real decoder with stubbed models
# ---------------------------------------------------------------------------


def test_correct_order_passes(tmp_path: Path) -> None:
    res = _run(tmp_path, _GOOD_LCRC, ["LEFT", "CENTER", "RIGHT", "CENTER"])
    assert res.status == "PASS", res
    assert res.reason_codes == ["ACTIVE_CHALLENGE_COMPLETED"]
    assert res.observed_sequence == ["CENTER", "LEFT", "CENTER", "RIGHT", "CENTER"]
    assert res.expected_sequence == ["LEFT", "CENTER", "RIGHT", "CENTER"]
    assert res.reference_frame is not None and res.reference_frame.ndim == 3
    assert res.min_identity_consistency == pytest.approx(1.0)
    assert res.sampled_frames == len(_GOOD_LCRC)
    assert res.usable_frames == len(_GOOD_LCRC)


def test_turn_directly_left_to_right_passes(tmp_path: Path) -> None:
    script = _expand([("C", 8), ("L", 6), ("R", 6), ("C", 8)])
    res = _run(tmp_path, script, ["LEFT", "RIGHT", "CENTER"])
    assert res.status == "PASS", res


def test_wrong_order_fails(tmp_path: Path) -> None:
    res = _run(tmp_path, _GOOD_LCRC, ["RIGHT", "CENTER", "LEFT", "CENTER"])
    assert res.status == "FAIL"
    assert "CHALLENGE_SEQUENCE_MISMATCH" in res.reason_codes
    assert res.reference_frame is None


def test_extra_turn_fails(tmp_path: Path) -> None:
    script = _GOOD_LCRC + _expand([("L", 4), ("C", 4)])
    res = _run(tmp_path, script, ["LEFT", "CENTER", "RIGHT", "CENTER"])
    assert res.status == "FAIL"
    assert "UNEXPECTED_TURN" in res.reason_codes


def test_wiggle_everything_fails(tmp_path: Path) -> None:
    script = _expand([("C", 4)] + [("L", 3), ("R", 3)] * 4 + [("C", 4)])
    res = _run(tmp_path, script, ["LEFT", "RIGHT", "CENTER"])
    assert res.status == "FAIL"
    assert "UNEXPECTED_TURN" in res.reason_codes


def test_not_centered_at_start_fails(tmp_path: Path) -> None:
    script = _expand([("L", 6), ("C", 6), ("R", 6), ("C", 6)])
    res = _run(tmp_path, script, ["LEFT", "CENTER", "RIGHT", "CENTER"])
    assert res.status == "FAIL"
    assert "NOT_CENTERED_AT_START" in res.reason_codes


def test_static_center_only_fails_incomplete(tmp_path: Path) -> None:
    res = _run(tmp_path, ["C"] * 25, ["LEFT", "CENTER", "RIGHT"])
    assert res.status == "FAIL"
    assert res.observed_sequence == ["CENTER"]
    assert "CHALLENGE_INCOMPLETE" in res.reason_codes


def test_multiple_faces_fails(tmp_path: Path) -> None:
    script = list(_GOOD_LCRC)
    script[12] = "MULTI"
    res = _run(tmp_path, script, ["LEFT", "CENTER", "RIGHT", "CENTER"])
    assert res.status == "FAIL"
    assert res.reason_codes == ["MULTIPLE_FACES"]


def test_identity_swap_mid_video_fails(tmp_path: Path) -> None:
    script = [tok if i < 15 else f"{tok}:1" for i, tok in enumerate(_GOOD_LCRC)]
    res = _run(tmp_path, script, ["LEFT", "CENTER", "RIGHT", "CENTER"])
    assert res.status == "FAIL"
    assert "IDENTITY_INCONSISTENT" in res.reason_codes
    assert res.min_identity_consistency is not None and res.min_identity_consistency < 0.363
    assert res.reference_frame is None


def test_too_few_usable_frames_is_insufficient(tmp_path: Path) -> None:
    script = [tok if i % 2 == 0 else ("NONE" if i % 4 == 1 else "BAD") for i, tok in enumerate(_GOOD_LCRC)]
    res = _run(tmp_path, script, ["LEFT", "CENTER", "RIGHT", "CENTER"])
    assert res.status == "INSUFFICIENT_EVIDENCE"
    assert res.reason_codes == ["INSUFFICIENT_USABLE_FRAMES"]
    assert res.usable_frames < res.sampled_frames


def test_mirrored_flag_flips_direction(tmp_path: Path) -> None:
    expected = ["LEFT", "CENTER", "RIGHT", "CENTER"]
    mirrored = _run(tmp_path, _GOOD_LCRC, expected, ActiveChallengeConfig(frames_mirrored=True))
    assert mirrored.status == "FAIL"
    assert mirrored.observed_sequence == ["CENTER", "RIGHT", "CENTER", "LEFT", "CENTER"]
    flipped = _run(tmp_path, _GOOD_LCRC, ["RIGHT", "CENTER", "LEFT", "CENTER"], ActiveChallengeConfig(frames_mirrored=True))
    assert flipped.status == "PASS"


def test_detector_error_is_processing_error(tmp_path: Path) -> None:
    script = list(_GOOD_LCRC)
    script[3] = "ERR"
    res = _run(tmp_path, script, ["LEFT", "CENTER", "RIGHT", "CENTER"])
    assert res.status == "PROCESSING_ERROR"
    assert res.reason_codes == ["DETECTOR_ERROR"]


def test_detector_exception_is_processing_error(tmp_path: Path) -> None:
    class Exploding:
        def detect(self, *a, **k):
            raise RuntimeError("model crashed")

    vid = _write_video(tmp_path / "x.avi", 60)
    res = evaluate_active_challenge(vid, ["LEFT", "RIGHT", "CENTER"], Exploding(), StubRecognizer(), StubQuality())
    assert res.status == "PROCESSING_ERROR"
    assert res.reason_codes == ["PIPELINE_EXCEPTION"]
    assert "model crashed" in (res.error or "")


def test_missing_video_is_processing_error(tmp_path: Path) -> None:
    res = evaluate_active_challenge(
        tmp_path / "missing.avi", ["LEFT", "RIGHT", "CENTER"], ScriptedDetector(["C"]), StubRecognizer(), StubQuality()
    )
    assert res.status == "PROCESSING_ERROR"
    assert res.reason_codes == ["FILE_NOT_FOUND"]


def test_too_short_video_is_insufficient(tmp_path: Path) -> None:
    res = _run(tmp_path, ["C"] * 8, ["LEFT", "RIGHT", "CENTER"])  # ~0.8 s
    assert res.status == "INSUFFICIENT_EVIDENCE"
    assert res.reason_codes == ["VIDEO_TOO_SHORT"]


def test_sample_cap_fails_closed(tmp_path: Path) -> None:
    cfg = ActiveChallengeConfig(max_sampled_frames=20)
    res = _run(tmp_path, _GOOD_LCRC, ["LEFT", "CENTER", "RIGHT", "CENTER"], cfg)
    assert res.status == "INSUFFICIENT_EVIDENCE"
    assert res.reason_codes == ["SAMPLE_LIMIT_REACHED"]
    assert res.sampled_frames == 20


def test_invalid_expected_sequence_is_processing_error(tmp_path: Path) -> None:
    res = _run(tmp_path, _GOOD_LCRC, ["CENTER", "LEFT", "RIGHT"])
    assert res.status == "PROCESSING_ERROR"
    assert res.reason_codes == ["INVALID_CHALLENGE"]


# ---------------------------------------------------------------------------
# Real-model negative test
# ---------------------------------------------------------------------------


def test_real_models_static_photo_video_does_not_pass(tmp_path: Path) -> None:
    img, err = load_image(_PERSON_A_1)
    assert img is not None and err is None
    canvas = np.full((480, 480, 3), 128, dtype=np.uint8)
    canvas[20:460, 20:460] = cv2.resize(img, (440, 440), interpolation=cv2.INTER_AREA)
    path = tmp_path / "static.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), _FPS, (480, 480))
    assert writer.isOpened()
    try:
        for _ in range(66):  # ~2.2 s
            writer.write(canvas)
    finally:
        writer.release()

    res = evaluate_active_challenge(
        path,
        ["LEFT", "CENTER", "RIGHT", "CENTER"],
        detector=FaceDetector(_YUNET_PATH),
        recognizer=FaceRecognizer(_SFACE_PATH),
    )
    assert res.status != "PASS"
    assert res.status not in ("LIVE", "SPOOF")
    assert res.reference_frame is None
    # Measured on this fixture: all sampled frames usable, a single CENTER segment, no turns.
    assert res.status == "FAIL"
    assert "CHALLENGE_INCOMPLETE" in res.reason_codes
    assert res.observed_sequence == ["CENTER"]
