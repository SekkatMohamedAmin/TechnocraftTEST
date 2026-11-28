"""Staged biometric pipeline (spec section 7).

    ID IMAGE    -> Face Detection -> Face Crop -> Face Alignment -> Face Embedding ----------------.
    LIVE SELFIE -> Face Detection -> Face Crop -> Face Alignment -> Liveness -> Face Embedding -> Cosine
                                                                                   Similarity -> Decision Engine
                                                                                   -> PASS / FAIL (/ RETRY)

The "live selfie" is the best frontal frame of the server-issued head-turn challenge video
(DEC-019): liveness and matching come from one recording, so the face cannot be swapped between
steps. Liveness = active challenge (must PASS) AND passive anti-spoofing score (MiniFASNet,
DEC-018). Every stage appends a JSON-serialisable `StageRecord` (no images, no embeddings) so the
outcome is explainable in the staff review portal.

Raw images and embeddings stay in memory and are returned only as numpy arrays for the caller
(e.g. the server stores an embedding as the enrolled template); they are never serialised here.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Sequence

import cv2
import numpy as np

from ai.detection.face_detector import DetectedFace, DetectionResult, FaceDetector
from ai.liveness.active_challenge import ActiveChallengeConfig, ActiveChallengeResult, evaluate_active_challenge
from ai.liveness.passive_pad import PassiveAntiSpoofing
from ai.matching.similarity import compare_embeddings
from ai.models.manifest import capture_reproducibility_metadata, verify_model_integrity
from ai.pipeline.decision_engine import DecisionInputs, DecisionPolicy, DecisionResult, decide
from ai.quality.quality_assessor import QualityAssessor, QualityResult
from ai.recognition.face_recognizer import FaceRecognizer

DETECT_SIZE = (640, 640)
_METRIC_SCORE = {"PASS": 1.0, "WARNING": 0.6, "FAIL": 0.0}
GHOST_FACE_MAX_AREA_RATIO = 0.3  # a secondary face < 30% of the main portrait's area may be a ghost image
# A face covering more than this share of the "ID" photo cannot be a portrait printed on a card
# photographed whole (typical: 1-9%). Blocks uploading a selfie or a close-up face as the ID (heuristic).
DOCUMENT_MAX_FACE_AREA_RATIO = 0.2


# --------------------------------------------------------------------------- records & models


@dataclass(frozen=True)
class StageRecord:
    branch: str  # "id" | "live" | "match" | "decision"
    stage: str
    status: str  # "OK" | "FAIL" | "SKIPPED" | "ERROR"
    detail: str
    latency_ms: float
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "branch": self.branch,
            "stage": self.stage,
            "status": self.status,
            "detail": self.detail,
            "latency_ms": round(self.latency_ms, 3),
            "data": self.data,
        }


@dataclass
class BiometricModels:
    """Models loaded once per process. Not thread-safe: call the pipeline under a lock."""

    detector: FaceDetector
    recognizer: FaceRecognizer
    selfie_quality: QualityAssessor
    document_quality: QualityAssessor
    pad: Optional[PassiveAntiSpoofing]
    reproducibility: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(
        cls,
        model_dir: str | Path,
        pad_enabled: bool = True,
        verify_integrity: bool = False,
        deterministic_cpu: bool = False,
    ) -> "BiometricModels":
        model_dir = Path(model_dir)
        if deterministic_cpu:
            cv2.setNumThreads(1)
        integrity = verify_model_integrity(model_dir, require_pad=pad_enabled, strict=verify_integrity)
        repro = capture_reproducibility_metadata(
            model_dir,
            pad_enabled=pad_enabled,
            deterministic_cpu=deterministic_cpu,
            integrity=integrity,
        )
        pad: Optional[PassiveAntiSpoofing] = None
        if pad_enabled:
            pad = PassiveAntiSpoofing(model_dir)
        return cls(
            detector=FaceDetector(model_dir / "face_detection_yunet_2023mar.onnx"),
            recognizer=FaceRecognizer(model_dir / "face_recognition_sface_2021dec.onnx"),
            selfie_quality=QualityAssessor(),
            document_quality=document_quality_assessor(),
            pad=pad,
            reproducibility=repro,
        )


def document_quality_assessor() -> QualityAssessor:
    """Quality profile for a photographed ID card (audit C1).

    The portrait is small relative to a whole-card photo (~1-5% of the image) and printed
    portraits are softer than live frames, so face-size and sharpness limits are relaxed;
    pose, illumination and boundary checks are unchanged. Uncalibrated (KI-04).
    """
    return QualityAssessor(
        min_area_ratio_fail=0.003,
        min_area_ratio_warn=0.008,
        min_laplacian_var_fail=15.0,
        min_laplacian_var_warn=35.0,
    )


def quality_score(result: QualityResult) -> float:
    """0..1 score: the worst measurable metric (PASS 1.0, WARNING 0.6, FAIL 0.0)."""
    scores = [_METRIC_SCORE[m.status] for m in result.metrics.values() if m.measurable and m.status in _METRIC_SCORE]
    if result.decision == "RETAKE_REQUIRED" or not scores:
        return 0.0
    return min(scores)


def select_document_face(
    detection: DetectionResult,
    image: Optional[np.ndarray] = None,
    recognizer: Optional[FaceRecognizer] = None,
    same_person_threshold: float = 0.363,
) -> tuple[Optional[DetectedFace], str]:
    """Pick the main ID portrait.

    Exactly two faces where the second is < 30% of the main face's area are accepted ONLY if the
    small face is the SAME person as the main one (an ID 'ghost' portrait). Otherwise -- e.g. a
    victim's card held next to an attacker's face -- the image is ambiguous and rejected.
    """
    if detection.status == "OK" and detection.selected_face is not None:
        return detection.selected_face, "SINGLE_FACE"
    if detection.status == "MULTIPLE_FACES" and len(detection.faces) == 2:
        ranked = sorted(detection.faces, key=lambda f: f.bbox[2] * f.bbox[3], reverse=True)
        main_area = ranked[0].bbox[2] * ranked[0].bbox[3]
        second_area = ranked[1].bbox[2] * ranked[1].bbox[3]
        if main_area > 0 and second_area / main_area < GHOST_FACE_MAX_AREA_RATIO:
            if image is None or recognizer is None:
                return None, "AMBIGUOUS_MULTIPLE_FACES"
            main_emb = recognizer.extract_embedding(image, ranked[0].raw_row)
            ghost_emb = recognizer.extract_embedding(image, ranked[1].raw_row)
            if main_emb.embedding is None or ghost_emb.embedding is None:
                return None, "AMBIGUOUS_MULTIPLE_FACES"
            if float(np.dot(main_emb.embedding, ghost_emb.embedding)) >= same_person_threshold:
                return ranked[0], "GHOST_IMAGE_SAME_PERSON"
        return None, "AMBIGUOUS_MULTIPLE_FACES"
    return None, "AMBIGUOUS_MULTIPLE_FACES" if detection.status == "MULTIPLE_FACES" else detection.status


def crop_face(
    image: np.ndarray, bbox: Sequence[float], margin: float = 0.2
) -> tuple[np.ndarray, tuple[int, int]]:
    """Spec stage 'Face Crop': face box enlarged by `margin`, clamped; returns (crop, (x0, y0))."""
    h_img, w_img = image.shape[:2]
    x, y, w, h = (float(v) for v in bbox)
    x1 = max(0, int(x - w * margin))
    y1 = max(0, int(y - h * margin))
    x2 = min(w_img, int(x + w * (1 + margin)))
    y2 = min(h_img, int(y + h * (1 + margin)))
    if x2 <= x1 or y2 <= y1:
        raise ValueError("Face box lies outside the image.")
    return image[y1:y2, x1:x2].copy(), (x1, y1)


def shift_face_row(raw_row: np.ndarray, offset: tuple[int, int]) -> np.ndarray:
    """Translate a YuNet row (bbox + 5 landmarks) into crop coordinates."""
    row = np.asarray(raw_row, dtype=np.float32).copy()
    dx, dy = float(offset[0]), float(offset[1])
    row[0] -= dx
    row[1] -= dy
    row[4:14:2] -= dx
    row[5:14:2] -= dy
    return row


def _ms(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000.0


# --------------------------------------------------------------------------- branches


@dataclass
class FaceBranch:
    stages: list[StageRecord]
    face: Optional[DetectedFace] = None
    crop: Optional[np.ndarray] = None
    aligned: Optional[np.ndarray] = None
    embedding: Optional[np.ndarray] = None
    quality_score: Optional[float] = None
    blocking_reason: Optional[str] = None


def _detect_crop_align(
    branch: str,
    image: np.ndarray,
    models: BiometricModels,
    *,
    document: bool,
    detection: Optional[DetectionResult] = None,
    face: Optional[DetectedFace] = None,
    match_threshold: float = 0.363,
) -> FaceBranch:
    out = FaceBranch(stages=[])
    # Face Detection
    t0 = time.perf_counter()
    if face is None:
        if detection is None:
            detection = models.detector.detect(image, target_size=DETECT_SIZE, resize_mode="aspect_dynamic")
            if document and detection.status == "NO_FACE":
                detection = models.detector.detect(image, target_size=None, resize_mode="aspect_dynamic")
        if document:
            face, note = select_document_face(detection, image, models.recognizer, match_threshold)
            if face is not None:
                area_ratio = (face.bbox[2] * face.bbox[3]) / float(image.shape[0] * image.shape[1])
                if area_ratio > DOCUMENT_MAX_FACE_AREA_RATIO:
                    face, note = None, "FACE_TOO_LARGE_FOR_DOCUMENT"
        else:
            face, note = (detection.selected_face, "SINGLE_FACE") if detection.status == "OK" else (None, detection.status)
        if face is None:
            out.stages.append(StageRecord(branch, "face_detection", "FAIL", note, _ms(t0), {"face_count": detection.face_count}))
            out.blocking_reason = f"{branch.upper()}_{'NO_FACE' if note == 'NO_FACE' else note}"
            return out
        out.stages.append(
            StageRecord(branch, "face_detection", "OK", note, _ms(t0),
                        {"face_count": detection.face_count, "confidence": round(float(face.score), 4)})
        )
    else:
        out.stages.append(StageRecord(branch, "face_detection", "OK", "FROM_CHALLENGE_FRAME", _ms(t0),
                                      {"confidence": round(float(face.score), 4)}))
    out.face = face

    # Quality (spec 8.1 output: "quality information")
    t0 = time.perf_counter()
    single = DetectionResult(
        status="OK", face_count=1, faces=[face], selected_face=face, input_size=(image.shape[1], image.shape[0]),
        resize_mode="aspect_dynamic", latency_ms=0.0,
    )
    qres = (models.document_quality if document else models.selfie_quality).assess(image, single)
    out.quality_score = quality_score(qres)
    out.stages.append(
        StageRecord(branch, "image_quality", "OK" if qres.decision != "RETAKE_REQUIRED" else "FAIL",
                    qres.decision, _ms(t0),
                    {"quality_score": out.quality_score, "profile": "document" if document else "selfie",
                     "reasons": list(qres.reasons)})
    )

    # Face Crop
    t0 = time.perf_counter()
    try:
        out.crop, crop_offset = crop_face(image, face.bbox)
        out.stages.append(StageRecord(branch, "face_crop", "OK", "BBOX_WITH_MARGIN", _ms(t0),
                                      {"crop_size": [int(out.crop.shape[1]), int(out.crop.shape[0])]}))
    except ValueError as exc:
        out.stages.append(StageRecord(branch, "face_crop", "ERROR", str(exc), _ms(t0)))
        out.blocking_reason = f"{branch.upper()}_CROP_FAILED"
        return out

    # Face Alignment
    t0 = time.perf_counter()
    try:
        # Alignment consumes the crop (landmarks translated into crop coordinates).
        out.aligned = models.recognizer.align(out.crop, shift_face_row(face.raw_row, crop_offset))
        out.stages.append(StageRecord(branch, "face_alignment", "OK", "FIVE_POINT_SIMILARITY_ON_CROP", _ms(t0),
                                      {"aligned_size": [int(out.aligned.shape[1]), int(out.aligned.shape[0])]}))
    except Exception as exc:  # includes cv2.error; recorded as an ERROR stage, never swallowed
        out.stages.append(StageRecord(branch, "face_alignment", "ERROR", f"{type(exc).__name__}: {exc}", _ms(t0)))
        out.blocking_reason = f"{branch.upper()}_ALIGNMENT_FAILED"
    return out


def _embed(branch: str, out: FaceBranch, models: BiometricModels, extra: Sequence[np.ndarray] = ()) -> None:
    """Face Embedding; for the live branch, averages with extra frontal-frame embeddings."""
    t0 = time.perf_counter()
    if out.aligned is None:
        out.stages.append(StageRecord(branch, "face_embedding", "SKIPPED", "NO_ALIGNED_FACE", 0.0))
        return
    emb = models.recognizer.embed_aligned(out.aligned)
    if emb.status != "OK" or emb.embedding is None:
        out.stages.append(StageRecord(branch, "face_embedding", "ERROR", emb.error or emb.status, _ms(t0)))
        out.blocking_reason = out.blocking_reason or f"{branch.upper()}_EMBEDDING_FAILED"
        return
    vectors = [np.asarray(emb.embedding, dtype=np.float32)] + [np.asarray(e, dtype=np.float32) for e in extra]
    mean = np.mean(vectors, axis=0)
    norm = float(np.linalg.norm(mean))
    out.embedding = mean / norm if norm > 0 else vectors[0]
    out.stages.append(StageRecord(branch, "face_embedding", "OK", "SFACE_128D", _ms(t0),
                                  {"frames_averaged": len(vectors), "model": "sface_2021dec"}))


def process_id_image(image: np.ndarray, models: BiometricModels, match_threshold: float = 0.363) -> FaceBranch:
    """ID IMAGE -> Face Detection -> Face Crop -> Face Alignment -> Face Embedding."""
    out = _detect_crop_align("id", image, models, document=True, match_threshold=match_threshold)
    if out.blocking_reason is None:
        _embed("id", out, models)
    return out


@dataclass
class LiveBranch(FaceBranch):
    challenge: Optional[ActiveChallengeResult] = None
    liveness_score: Optional[float] = None
    liveness_failures: list[str] = field(default_factory=list)


def process_live_video(
    video_path: str | Path,
    expected_sequence: Sequence[str],
    models: BiometricModels,
    challenge_config: ActiveChallengeConfig = ActiveChallengeConfig(),
    liveness_threshold: float = 0.5,
) -> LiveBranch:
    """LIVE SELFIE (best challenge frame) -> Detection -> Crop -> Alignment -> Liveness -> Embedding."""
    t0 = time.perf_counter()
    challenge = evaluate_active_challenge(
        video_path, expected_sequence, models.detector, models.recognizer, models.selfie_quality, config=challenge_config
    )
    out = LiveBranch(stages=[], challenge=challenge)
    out.stages.append(
        StageRecord("live", "active_challenge", "OK" if challenge.status == "PASS" else "FAIL", challenge.status,
                    _ms(t0), {"reason_codes": list(challenge.reason_codes), "sampled_frames": challenge.sampled_frames,
                              "usable_frames": challenge.usable_frames,
                              "min_identity_consistency": challenge.min_identity_consistency})
    )
    if challenge.status == "FAIL":
        out.liveness_failures.append(f"CHALLENGE_{challenge.reason_codes[0] if challenge.reason_codes else 'FAILED'}")
        return out
    if challenge.status != "PASS" or not challenge.center_frames:
        out.blocking_reason = f"LIVE_{challenge.reason_codes[0] if challenge.reason_codes else challenge.status}"
        return out

    best = challenge.center_frames[0]
    branch = _detect_crop_align("live", best.image, models, document=False, face=best.face)
    out.stages.extend(branch.stages)
    out.face, out.crop, out.aligned = branch.face, branch.crop, branch.aligned
    out.quality_score, out.blocking_reason = branch.quality_score, branch.blocking_reason

    # Liveness (spec position: after alignment, before embedding)
    t0 = time.perf_counter()
    if models.pad is None:
        out.stages.append(StageRecord("live", "liveness", "FAIL", "PAD_MODEL_UNAVAILABLE", _ms(t0),
                                      {"active_challenge": "PASS", "passive_score": None}))
        out.blocking_reason = out.blocking_reason or "PAD_UNAVAILABLE"
    else:
        pad = models.pad.score_frames([(c.image, c.face) for c in challenge.center_frames])
        if pad.status != "OK" or pad.live_score is None:
            out.stages.append(StageRecord("live", "liveness", "ERROR", pad.error or pad.status, _ms(t0)))
            out.blocking_reason = out.blocking_reason or "PAD_ERROR"
        else:
            # Active challenge PASS is a gate; the numeric liveness score is the passive PAD score.
            out.liveness_score = pad.live_score
            out.stages.append(
                StageRecord("live", "liveness", "OK", "ACTIVE_CHALLENGE_PASS_AND_PASSIVE_PAD", _ms(t0),
                            {"active_challenge": "PASS", "passive_score": pad.live_score,
                             "frame_scores": pad.frame_scores, "pad_model": pad.model,
                             "validated": False})
            )

    # Liveness gates the embedding: a frame judged not live is never compared with anyone,
    # so a failed spoof attempt reveals nothing about whether it would have matched.
    if out.liveness_score is not None and out.liveness_score < liveness_threshold:
        out.stages.append(StageRecord("live", "face_embedding", "SKIPPED", "LIVENESS_BELOW_THRESHOLD", 0.0))
        return out
    if out.blocking_reason is None:
        _embed("live", out, models, extra=[c.embedding for c in challenge.center_frames[1:]])
    return out


# --------------------------------------------------------------------------- orchestration


@dataclass
class PipelineResult:
    decision: DecisionResult
    stages: list[StageRecord]
    live_embedding: Optional[np.ndarray]  # template candidate (never serialised)
    latency_ms: float
    reproducibility: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.decision.to_dict(),
            "stages": [s.to_dict() for s in self.stages],
            "latency_ms": round(self.latency_ms, 3),
            "pipeline_version": "dec019-staged-v1",
            "reproducibility": self.reproducibility,
        }


def _finish(
    stages: list[StageRecord],
    id_quality: Optional[float],
    live: LiveBranch,
    reference: Optional[np.ndarray],
    blocking: list[str],
    policy: DecisionPolicy,
    t_start: float,
    reproducibility: Optional[dict[str, Any]] = None,
) -> PipelineResult:
    similarity: Optional[float] = None
    if reference is not None and live.embedding is not None:
        t0 = time.perf_counter()
        sim = compare_embeddings(np.asarray(reference, dtype=np.float32), live.embedding)
        if sim.status == "OK" and sim.cosine_similarity is not None:
            similarity = round(float(sim.cosine_similarity), 5)
            stages.append(StageRecord("match", "face_comparison", "OK", "COSINE_SIMILARITY", _ms(t0),
                                      {"face_similarity": similarity}))
        else:
            stages.append(StageRecord("match", "face_comparison", "ERROR", sim.error or sim.status, _ms(t0)))
            blocking.append("MATCHING_FAILED")
    else:
        stages.append(StageRecord("match", "face_comparison", "SKIPPED", "MISSING_EMBEDDING", 0.0))

    qualities = [q for q in (id_quality, live.quality_score) if q is not None]
    decision = decide(
        DecisionInputs(
            face_similarity=similarity,
            liveness_score=live.liveness_score,
            quality_score=min(qualities) if qualities else None,
            blocking_reasons=blocking,
            liveness_failures=list(live.liveness_failures),
        ),
        policy,
    )
    stages.append(StageRecord("decision", "decision_engine", "OK", decision.reason, 0.0, decision.to_dict()))
    return PipelineResult(decision, stages, live.embedding, _ms(t_start), reproducibility or {})


def run_kyc_pipeline(
    id_image: np.ndarray,
    video_path: str | Path,
    expected_sequence: Sequence[str],
    models: BiometricModels,
    policy: DecisionPolicy = DecisionPolicy(),
    demo_liveness_bypass: bool = False,
) -> PipelineResult:
    """Onboarding: ID portrait vs live challenge selfie.

    `demo_liveness_bypass` (DEC-027, dev/demo only) lets a failed head-turn challenge continue to the face match,
    labelled DEMO_BYPASS. The step-up / login pipeline below never takes this flag.
    """
    t_start = time.perf_counter()
    id_branch = process_id_image(id_image, models, policy.match_threshold)
    live = process_live_video(video_path, expected_sequence, models,
                              challenge_config=ActiveChallengeConfig(demo_bypass=demo_liveness_bypass),
                              liveness_threshold=policy.liveness_threshold)
    blocking = [r for r in (id_branch.blocking_reason, live.blocking_reason) if r]
    return _finish(
        id_branch.stages + live.stages,
        id_branch.quality_score,
        live,
        id_branch.embedding,
        blocking,
        policy,
        t_start,
        models.reproducibility,
    )


def run_step_up_pipeline(
    template_embedding: np.ndarray,
    video_path: str | Path,
    expected_sequence: Sequence[str],
    models: BiometricModels,
    policy: DecisionPolicy = DecisionPolicy(),
) -> PipelineResult:
    """Payment / login: enrolled template vs live challenge selfie."""
    t_start = time.perf_counter()
    live = process_live_video(video_path, expected_sequence, models, liveness_threshold=policy.liveness_threshold)
    stages = [StageRecord("id", "enrolled_template", "OK", "SFACE_TEMPLATE", 0.0, {"model": "sface_2021dec"})]
    blocking = [live.blocking_reason] if live.blocking_reason else []
    return _finish(
        stages + live.stages,
        None,
        live,
        template_embedding,
        blocking,
        policy,
        t_start,
        models.reproducibility,
    )
