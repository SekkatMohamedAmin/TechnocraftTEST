"""Active challenge-response head-turn check (WEAK liveness signal, NOT PAD).

What this module does
---------------------
The server issues a random sequence of head poses (e.g. ``["LEFT", "CENTER",
"RIGHT", "CENTER"]``). The user records a short selfie video performing it.
This module stream-decodes the video, detects the face in each sampled frame
(YuNet), estimates a coarse 2D yaw proxy from the 5 landmarks, collapses the
per-frame poses into segments, and checks that:

* the recording starts CENTER,
* the requested poses appear in order, with no extra LEFT/RIGHT turns,
* the same identity is present throughout (SFace cosine of every usable frame
  versus the best CENTER reference frame),
* enough frames are usable and exactly one face is ever present.

What this module does NOT do
----------------------------
This is a weak, honestly-labelled challenge-response check. It is **not**
presentation-attack detection (PAD) and never emits ``LIVE`` / ``SPOOF``. It
does not defeat a replayed recording of the same person that happens to match
the sequence, a real-time deepfake / face-reenactment puppet, a 3D mask, or
camera/video injection. Its value is: a pre-recorded static photo or a generic
pre-recorded video is unlikely to match a fresh random sequence. Passive
anti-spoofing remains unavailable in this repository.

Yaw convention (IMPORTANT for the mobile app)
---------------------------------------------
``yaw_ratio = (nose_x - eye_midpoint_x) / interocular_distance`` computed in the
**image coordinates of the decoded frames** (x grows to the right of the image).

* ``LEFT``  = nose displaced toward image-left  (negative ratio)
* ``RIGHT`` = nose displaced toward image-right (positive ratio)
* ``CENTER`` = near-frontal

For an un-mirrored front-camera recording (the stored file is what the camera
sensor saw), the subject turning their head toward *their own* right moves the
nose toward image-left, i.e. ``LEFT`` here. The mobile app is responsible for
mapping these image-space labels to user-facing instructions consistently with
whether its stored video is mirrored. If the decoded frames are mirrored
(selfie-preview style), set ``ActiveChallengeConfig.frames_mirrored=True`` and
the sign is flipped so labels refer to the un-mirrored image space.

All thresholds below are uncalibrated geometric heuristics; they must be
calibrated on consented head-turn recordings before any accuracy claim.
"""

from __future__ import annotations

import math
import random
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional, Sequence

import numpy as np

from ai.detection.face_detector import DetectedFace, FaceDetector, ResizeMode
from ai.liveness.video_decoder import (
    VideoSamplingConfig,
    VideoStreamSummary,
    iter_sampled_video_frames,
)
from ai.quality.quality_assessor import QualityAssessor
from ai.recognition.face_recognizer import FaceRecognizer

ChallengeStep = Literal["LEFT", "RIGHT", "CENTER"]
ActiveChallengeStatus = Literal["PASS", "FAIL", "INSUFFICIENT_EVIDENCE", "PROCESSING_ERROR"]

VALID_STEPS: tuple[str, ...] = ("LEFT", "RIGHT", "CENTER")
TURN_STEPS: tuple[str, ...] = ("LEFT", "RIGHT")
MIN_CHALLENGE_LENGTH = 3
MAX_CHALLENGE_LENGTH = 6

# Sentinel for frames whose |yaw_ratio| falls in the hysteresis band.
_AMBIGUOUS = "AMBIGUOUS"


# ---------------------------------------------------------------------------
# Challenge generation / validation
# ---------------------------------------------------------------------------


def validate_challenge_sequence(sequence: Sequence[str]) -> Optional[str]:
    """Return an error string if ``sequence`` violates the challenge rules, else None.

    Rules: length 3..6; steps in {LEFT, RIGHT, CENTER}; no two consecutive
    identical steps; first step != CENTER; at least one LEFT and one RIGHT.
    """
    if isinstance(sequence, (str, bytes)):
        return "Challenge sequence must be a sequence of steps, not a string."
    steps = list(sequence)
    if not (MIN_CHALLENGE_LENGTH <= len(steps) <= MAX_CHALLENGE_LENGTH):
        return f"Challenge length must be {MIN_CHALLENGE_LENGTH}..{MAX_CHALLENGE_LENGTH}, got {len(steps)}."
    for s in steps:
        if s not in VALID_STEPS:
            return f"Invalid challenge step {s!r}; expected one of {VALID_STEPS}."
    if steps[0] == "CENTER":
        return "First challenge step must not be CENTER (recording begins centered)."
    for a, b in zip(steps, steps[1:]):
        if a == b:
            return f"Challenge has consecutive identical steps ({a!r})."
    if "LEFT" not in steps or "RIGHT" not in steps:
        return "Challenge must contain at least one LEFT and one RIGHT."
    return None


def generate_challenge(length: int = 4, rng: Optional[random.Random] = None) -> list[str]:
    """Generate a random head-pose challenge sequence.

    Uses ``secrets.SystemRandom`` (CSPRNG) by default; pass a seeded
    ``random.Random`` only for tests. Rules: no two consecutive identical
    steps; first step != CENTER; contains at least one LEFT and one RIGHT.
    ``length`` must be 3..6, else ``ValueError``.
    """
    if isinstance(length, bool) or not isinstance(length, int):
        raise ValueError(f"length must be an int in {MIN_CHALLENGE_LENGTH}..{MAX_CHALLENGE_LENGTH}")
    if not (MIN_CHALLENGE_LENGTH <= length <= MAX_CHALLENGE_LENGTH):
        raise ValueError(f"length must be in {MIN_CHALLENGE_LENGTH}..{MAX_CHALLENGE_LENGTH}, got {length}")
    r: random.Random = rng if rng is not None else secrets.SystemRandom()

    # Rejection sampling over a tiny space (<= 2 * 2^5 = 64 valid prefixes):
    # constructs a uniform draw over valid sequences, terminates quickly.
    for _ in range(10_000):
        seq = [r.choice(TURN_STEPS)]
        while len(seq) < length:
            seq.append(r.choice([s for s in VALID_STEPS if s != seq[-1]]))
        if validate_challenge_sequence(seq) is None:
            return seq
    raise RuntimeError("Failed to generate a valid challenge sequence")  # pragma: no cover


# ---------------------------------------------------------------------------
# Config / result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ActiveChallengeConfig:
    """Thresholds for the active head-turn challenge (uncalibrated heuristics).

    Yaw-threshold geometry: with nose-tip depth ``d`` in front of the eye
    plane and true interocular distance ``D``, a head yaw ``theta`` moves the
    nose by ~``d*sin(theta)`` while the projected interocular distance shrinks
    to ~``D*cos(theta)``, so ``yaw_ratio ~= (d/D) * tan(theta)``. Typical adult
    anthropometry gives ``d/D ~= 0.5`` (nose protrusion ~30-35 mm, IOD ~60-65 mm).

    * ``turn_yaw_threshold = 0.20`` -> ~22 deg: a deliberate head turn
      clearly exceeds it, while frontal landmark jitter / slight posture
      asymmetry (typically |ratio| < ~0.05-0.08 for YuNet) does not.
    * ``center_yaw_threshold = 0.08`` -> ~9 deg: generous enough for a
      relaxed "look straight" pose.
    * Values in (0.08, 0.20) are AMBIGUOUS (hysteresis): they neither start
      nor break a segment, so transitional frames cannot create spurious poses.
    * Note: the default ``QualityAssessor`` marks |ratio| > 0.55 (~48 deg) as
      RETAKE_REQUIRED, so extreme over-turns are unusable frames; the app
      should instruct a moderate (~30 deg) turn.

    Sampling: 0.1 s interval (10 fps effective) with ``min_segment_frames=2``
    means a pose must be held >= ~0.2 s to count. 150 frames * 0.1 s = 15 s,
    matching ``max_duration_seconds``.
    """

    sample_interval_seconds: float = 0.1
    max_sampled_frames: int = 500
    min_duration_seconds: float = 1.5
    max_duration_seconds: float = 15.0
    # DEC-027 demo fallback: when True and a centred reference frame exists, a FAILED challenge is reported as
    # PASS with reason codes ["DEMO_BYPASS", <original reasons>]. Never enabled by default; the backend only
    # sets it for KYC onboarding when BEA_DEMO_LIVENESS_BYPASS is on in development/demo.
    demo_bypass: bool = False
    turn_yaw_threshold: float = 0.20
    center_yaw_threshold: float = 0.08
    min_segment_frames: int = 2
    min_usable_frame_ratio: float = 0.6
    min_identity_consistency: float = 0.363  # SFace published cosine threshold (uncalibrated here)
    frames_mirrored: bool = False
    max_center_frames: int = 5  # frontal frames handed to PAD / template averaging (memory bound)


@dataclass(frozen=True)
class CenterFrame:
    """A frontal (CENTER) frame kept for downstream liveness/matching stages (bounded, PASS only)."""

    image: np.ndarray  # BGR copy
    face: DetectedFace
    embedding: np.ndarray  # L2-normalised SFace embedding of `face`
    quality_decision: str


@dataclass(frozen=True)
class ActiveChallengeResult:
    """Outcome of the active challenge. Never LIVE/SPOOF; not PAD."""

    status: ActiveChallengeStatus
    reason_codes: list[str]
    expected_sequence: list[str]
    observed_sequence: list[str]
    sampled_frames: int
    usable_frames: int
    min_identity_consistency: Optional[float]
    reference_frame: Optional[np.ndarray]  # best CENTER frame (BGR); only set on PASS
    latency_ms: float
    error: Optional[str] = None
    # Best CENTER frames (best first, at most `max_center_frames`); only populated on PASS.
    center_frames: list[CenterFrame] = field(default_factory=list)


def _validate_config(config: ActiveChallengeConfig) -> Optional[str]:
    if not (config.sample_interval_seconds > 0.0 and math.isfinite(config.sample_interval_seconds)):
        return "sample_interval_seconds must be a positive finite number"
    if config.max_sampled_frames <= 0:
        return "max_sampled_frames must be positive"
    if not (0.0 < config.min_duration_seconds <= config.max_duration_seconds):
        return "min_duration_seconds must be > 0 and <= max_duration_seconds"
    if not (0.0 <= config.center_yaw_threshold < config.turn_yaw_threshold):
        return "center_yaw_threshold must be >= 0 and < turn_yaw_threshold"
    if config.min_segment_frames < 1:
        return "min_segment_frames must be >= 1"
    if not (0.0 < config.min_usable_frame_ratio <= 1.0):
        return "min_usable_frame_ratio must be in (0, 1]"
    if not (-1.0 <= config.min_identity_consistency <= 1.0):
        return "min_identity_consistency must be in [-1, 1]"
    return None


# ---------------------------------------------------------------------------
# Pose geometry & sequence logic (pure functions, unit-testable)
# ---------------------------------------------------------------------------


def compute_yaw_ratio(landmarks_5pt: np.ndarray, mirrored: bool = False) -> Optional[float]:
    """2D yaw proxy from YuNet 5-pt landmarks (0=right_eye, 1=left_eye, 2=nose).

    Returns None when the interocular distance is too small (< 5 px) to be reliable.
    """
    pts = np.asarray(landmarks_5pt, dtype=np.float64)
    if pts.shape != (5, 2) or not np.all(np.isfinite(pts)):
        return None
    iod = float(np.linalg.norm(pts[1] - pts[0]))
    if iod < 5.0:
        return None
    eye_mid_x = 0.5 * (pts[0, 0] + pts[1, 0])
    ratio = float((pts[2, 0] - eye_mid_x) / iod)
    return -ratio if mirrored else ratio


def classify_pose(yaw_ratio: float, config: ActiveChallengeConfig) -> str:
    """Map a yaw ratio to LEFT / RIGHT / CENTER / AMBIGUOUS (hysteresis band)."""
    if abs(yaw_ratio) < config.center_yaw_threshold:
        return "CENTER"
    if yaw_ratio <= -config.turn_yaw_threshold:
        return "LEFT"
    if yaw_ratio >= config.turn_yaw_threshold:
        return "RIGHT"
    return _AMBIGUOUS


def collapse_pose_segments(labels: Sequence[str], min_segment_frames: int) -> list[str]:
    """Collapse per-frame pose labels into pose segments.

    AMBIGUOUS labels are ignored (they neither start nor break a run). Runs
    shorter than ``min_segment_frames`` are dropped, and adjacent identical
    surviving runs are merged.
    """
    runs: list[tuple[str, int]] = []
    for lab in labels:
        if lab not in VALID_STEPS:
            continue
        if runs and runs[-1][0] == lab:
            runs[-1] = (lab, runs[-1][1] + 1)
        else:
            runs.append((lab, 1))
    segments: list[str] = []
    for lab, n in runs:
        if n < min_segment_frames:
            continue
        if not segments or segments[-1] != lab:
            segments.append(lab)
    return segments


def _is_subsequence(needle: Sequence[str], haystack: Sequence[str]) -> bool:
    it = iter(haystack)
    return all(any(h == n for h in it) for n in needle)


def match_challenge_sequence(expected: Sequence[str], observed: Sequence[str]) -> list[str]:
    """Return failure reason codes ([] means the sequence matched).

    ``observed`` are collapsed segments; the first must be CENTER. The expected
    sequence must appear in order after that initial CENTER, and the LEFT/RIGHT
    turn segments observed must be exactly the turns requested (extra CENTER
    segments are tolerated, extra turns are not).
    """
    if not observed or observed[0] != "CENTER":
        return ["NOT_CENTERED_AT_START"]
    after = list(observed[1:])
    exp_turns = [s for s in expected if s in TURN_STEPS]
    obs_turns = [s for s in after if s in TURN_STEPS]

    reasons: list[str] = []
    if len(obs_turns) > len(exp_turns):
        reasons.append("UNEXPECTED_TURN")
    if obs_turns == exp_turns:
        if not _is_subsequence(expected, after):
            reasons.append("CHALLENGE_SEQUENCE_MISMATCH")  # e.g. missing return to CENTER
    elif len(obs_turns) < len(exp_turns) and _is_subsequence(obs_turns, exp_turns):
        reasons.append("CHALLENGE_INCOMPLETE")
    elif not (len(obs_turns) > len(exp_turns) and _is_subsequence(exp_turns, obs_turns)):
        reasons.append("CHALLENGE_SEQUENCE_MISMATCH")
    return reasons


# ---------------------------------------------------------------------------
# Main evaluator
# ---------------------------------------------------------------------------


def evaluate_active_challenge(
    video_path: str | Path,
    expected_sequence: Sequence[str],
    detector: FaceDetector,
    recognizer: FaceRecognizer,
    quality_assessor: Optional[QualityAssessor] = None,
    config: ActiveChallengeConfig = ActiveChallengeConfig(),
    target_size: Optional[tuple[int, int]] = (640, 640),
    resize_mode: ResizeMode = "aspect_dynamic",
) -> ActiveChallengeResult:
    """Evaluate a head-turn challenge video on CPU. Never returns LIVE/SPOOF.

    Memory: frames are processed one at a time; only the current best CENTER
    reference-frame candidate (one image copy) and per-frame 128-D embeddings
    are retained.
    """
    t0 = time.perf_counter()
    expected = [str(s) for s in expected_sequence] if not isinstance(expected_sequence, (str, bytes)) else []

    def _result(
        status: ActiveChallengeStatus,
        reasons: list[str],
        observed: Optional[list[str]] = None,
        sampled: int = 0,
        usable: int = 0,
        min_id: Optional[float] = None,
        ref: Optional[np.ndarray] = None,
        error: Optional[str] = None,
        centers: Optional[list[CenterFrame]] = None,
    ) -> ActiveChallengeResult:
        return ActiveChallengeResult(
            status=status,
            reason_codes=reasons,
            expected_sequence=list(expected),
            observed_sequence=list(observed or []),
            sampled_frames=sampled,
            usable_frames=usable,
            min_identity_consistency=min_id,
            reference_frame=ref,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            error=error,
            center_frames=list(centers or []),
        )

    seq_err = validate_challenge_sequence(expected_sequence)
    if seq_err is not None:
        return _result("PROCESSING_ERROR", ["INVALID_CHALLENGE"], error=seq_err)
    cfg_err = _validate_config(config)
    if cfg_err is not None:
        return _result("PROCESSING_ERROR", ["INVALID_CONFIG"], error=cfg_err)

    assessor = quality_assessor or QualityAssessor()
    sampling_cfg = VideoSamplingConfig(
        sample_interval_seconds=config.sample_interval_seconds,
        max_sampled_frames=config.max_sampled_frames,
        min_duration_seconds=config.min_duration_seconds,
        max_duration_seconds=config.max_duration_seconds,
    )

    stream_info: dict[str, object] = {}
    sampled = 0
    labels: list[str] = []          # per usable frame pose label (in temporal order)
    embeddings: list[np.ndarray] = []  # per usable frame SFace embedding
    multi_face_frames = 0
    detector_error_frames = 0
    first_error: Optional[str] = None
    ref_key: Optional[tuple[int, float, float]] = None
    ref_image: Optional[np.ndarray] = None
    ref_index: Optional[int] = None  # index into `embeddings`
    # Bounded best-first CENTER candidates: (key, CenterFrame). Never more than max_center_frames.
    center_candidates: list[tuple[tuple[int, float, float], CenterFrame]] = []

    try:
        for frame in iter_sampled_video_frames(video_path, config=sampling_cfg, summary_out=stream_info):
            sampled += 1
            det = detector.detect(frame.image, target_size=target_size, resize_mode=resize_mode)
            if det.status in ("ERROR", "INVALID_IMAGE"):
                detector_error_frames += 1
                first_error = first_error or f"Detector {det.status} at frame {frame.frame_index}: {det.error}"
                continue
            if det.status == "MULTIPLE_FACES" or det.face_count > 1:
                multi_face_frames += 1
                continue
            face = det.selected_face
            if det.status != "OK" or face is None:
                continue  # NO_FACE: unusable frame

            qual = assessor.assess(frame.image, det)
            if qual.decision == "RETAKE_REQUIRED":
                continue

            yaw = compute_yaw_ratio(face.landmarks_5pt, mirrored=config.frames_mirrored)
            if yaw is None:
                continue

            emb_res = recognizer.extract_embedding(frame.image, face.raw_row)
            if emb_res.status != "OK" or emb_res.embedding is None:
                detector_error_frames += 1
                first_error = first_error or (
                    f"Embedding {emb_res.status} at frame {frame.frame_index}: {emb_res.error}"
                )
                continue

            label = classify_pose(yaw, config)
            labels.append(label)
            embeddings.append(np.asarray(emb_res.embedding, dtype=np.float32).reshape(-1))

            if label == "CENTER":
                key = (1 if qual.decision == "ACCEPTABLE" else 0, float(face.score), -abs(yaw))
                if ref_key is None or key > ref_key:
                    ref_key = key
                    ref_image = frame.image.copy()
                    ref_index = len(embeddings) - 1
                if config.max_center_frames > 0 and (
                    len(center_candidates) < config.max_center_frames or key > center_candidates[-1][0]
                ):
                    candidate = CenterFrame(
                        image=frame.image.copy(),
                        face=face,
                        embedding=embeddings[-1],
                        quality_decision=qual.decision,
                    )
                    center_candidates.append((key, candidate))
                    center_candidates.sort(key=lambda kc: kc[0], reverse=True)
                    del center_candidates[config.max_center_frames:]
    except Exception as exc:  # explicit fail-closed: surfaced as PROCESSING_ERROR, never swallowed
        return _result(
            "PROCESSING_ERROR",
            ["PIPELINE_EXCEPTION"],
            sampled=sampled,
            usable=len(labels),
            error=f"{type(exc).__name__}: {exc}",
        )

    summary = stream_info.get("summary")
    if not isinstance(summary, VideoStreamSummary):
        return _result("PROCESSING_ERROR", ["DECODER_NO_SUMMARY"], sampled=sampled,
                       error="Video decoder did not produce a summary")
    usable = len(labels)
    observed = collapse_pose_segments(labels, config.min_segment_frames)

    if summary.status != "OK":
        status: ActiveChallengeStatus = (
            "PROCESSING_ERROR" if summary.status == "PROCESSING_ERROR" else "INSUFFICIENT_EVIDENCE"
        )
        return _result(status, [summary.reason_code], observed, sampled, usable, error=summary.error)

    if summary.reliable_duration_seconds is not None and summary.reliable_duration_seconds > config.max_duration_seconds:
        return _result("INSUFFICIENT_EVIDENCE", ["VIDEO_TOO_LONG"], observed, sampled, usable,
                       error=f"Reliable duration {summary.reliable_duration_seconds:.2f}s > "
                             f"maximum {config.max_duration_seconds:.2f}s")
    if sampled >= config.max_sampled_frames:
        # Decoder stops at the cap; we cannot tell whether the video continued, so fail closed.
        return _result("INSUFFICIENT_EVIDENCE", ["SAMPLE_LIMIT_REACHED"], observed, sampled, usable,
                       error=f"Reached max_sampled_frames={config.max_sampled_frames}; video may be truncated")

    if detector_error_frames > 0:
        return _result("PROCESSING_ERROR", ["DETECTOR_ERROR"], observed, sampled, usable, error=first_error)

    if multi_face_frames > 0:
        return _result("FAIL", ["MULTIPLE_FACES"], observed, sampled, usable,
                       error=f"{multi_face_frames} sampled frame(s) contained more than one face")

    if sampled == 0 or (usable / float(sampled)) < config.min_usable_frame_ratio:
        return _result("INSUFFICIENT_EVIDENCE", ["INSUFFICIENT_USABLE_FRAMES"], observed, sampled, usable,
                       error=f"Usable frames {usable}/{sampled} below ratio {config.min_usable_frame_ratio:.2f}")

    reasons = match_challenge_sequence(expected, observed)

    min_id: Optional[float] = None
    if ref_index is not None:
        ref_emb = embeddings[ref_index]
        sims = [float(np.dot(ref_emb, e)) for i, e in enumerate(embeddings) if i != ref_index]
        min_id = round(min(sims), 5) if sims else None
        if min_id is not None and min_id < config.min_identity_consistency:
            reasons.append("IDENTITY_INCONSISTENT")
    else:
        if "NOT_CENTERED_AT_START" not in reasons:
            reasons.append("NO_CENTER_REFERENCE_FRAME")

    if reasons:
        # DEC-027: explicit demo fallback only (config.demo_bypass); the original failure reasons are kept.
        if config.demo_bypass and ref_image is not None:
            return _result(
                "PASS",
                ["DEMO_BYPASS", *reasons],
                observed,
                sampled,
                usable,
                min_id,
                ref_image,
                centers=[c for _, c in center_candidates],
            )
        # reference_frame is only released on PASS (minimise raw biometric data handed onward).
        return _result("FAIL", reasons, observed, sampled, usable, min_id, None)
    return _result(
        "PASS",
        ["ACTIVE_CHALLENGE_COMPLETED"],
        observed,
        sampled,
        usable,
        min_id,
        ref_image,
        centers=[c for _, c in center_candidates],
    )
