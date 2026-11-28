"""AI verification adapter isolating FastAPI from ai/ implementation details.

Reuses application-level FaceDetector, QualityAssessor, and FaceRecognizer
instances (loaded once, never per request) behind a sequential CPU lock.

Evidence paths:
- `verify_session` (legacy fixture still images): no liveness, so it NEVER returns APPROVED.
- `verify_active_challenge_session` / `verify_step_up` run the staged spec-section-7 pipeline
  (`ai.pipeline.biometric_pipeline`, DEC-019): ID/template branch + live branch (best frame of the
  server-issued head-turn video) -> active challenge gate + passive PAD score (MiniFASNet, DEC-018)
  -> cosine similarity -> decision engine. APPROVED only when
  `Settings.liveness_policy == "active_challenge"`. Full results (scores, stages) are kept
  server-side; clients get statuses and stable reason codes only.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Protocol, Sequence

import cv2
import numpy as np

from ai.detection.face_detector import FaceDetector, load_image
from ai.liveness.live_guidance import evaluate_live_guidance_frame
from ai.liveness.passive_pad import PassiveAntiSpoofing
from ai.models.manifest import capture_reproducibility_metadata
from ai.pipeline.biometric_pipeline import (
    BiometricModels,
    PipelineResult,
    StageRecord,
    document_quality_assessor,
    run_kyc_pipeline,
    run_step_up_pipeline,
)
from ai.pipeline.decision_engine import DecisionPolicy
from ai.pipeline.match_experiment import match_image_pair
from ai.quality.quality_assessor import QualityAssessor
from ai.recognition.face_recognizer import FaceRecognizer
from app.ai.fixture_registry import FixtureError, FixtureRegistry
from app.core.config import Settings, settings as default_settings
from app.schemas.kyc import ComponentCheckResult, LiveGuidanceResponse, VerificationOutcomeResponse

logger = logging.getLogger(__name__)

ACTIVE_CHALLENGE_METHOD = "ACTIVE_CHALLENGE"
_WEAK_LIVENESS_NOTE = "Weak liveness (active challenge-response); NOT presentation-attack detection."
PASSIVE_PAD_METHOD = "MINIFASNET_V2_V1SE"
_PAD_NOTE = (
    "Passive anti-spoofing (MiniFASNet ensemble, demo licence DEC-018); not validated on our population."
)


class VerificationAdapter(Protocol):
    """Protocol for biometric verification backends."""

    def verify_session(
        self,
        session_id: str,
        document_metadata: dict[str, Any],
        capture_metadata: dict[str, Any],
    ) -> VerificationOutcomeResponse:
        ...


def _new_verification_id() -> str:
    return f"ver_{uuid.uuid4().hex[:12]}"


def _not_measurable(detail: str) -> ComponentCheckResult:
    return ComponentCheckResult(status="NOT_MEASURABLE", measurable=False, score=None, detail=detail)


class RealAIVerificationAdapter:
    """Bridges FastAPI KYC sessions to standalone ai/ YuNet + Quality + SFace modules."""

    def __init__(
        self,
        fixture_registry: Optional[FixtureRegistry] = None,
        yunet_model_path: Optional[Path] = None,
        sface_model_path: Optional[Path] = None,
        fixtures_enabled: Optional[bool] = None,
        cfg: Optional[Settings] = None,
    ) -> None:
        self.cfg = cfg or default_settings
        self.fixtures_enabled = self.cfg.biometric_fixtures_enabled if fixtures_enabled is None else fixtures_enabled
        self.fixture_registry = fixture_registry or FixtureRegistry(
            base_dir=self.cfg.fixtures_dir,
            max_bytes=self.cfg.max_fixture_bytes,
        )
        self.yunet_model_path = yunet_model_path or self.cfg.yunet_model_path
        self.sface_model_path = sface_model_path or self.cfg.sface_model_path

        self._lock = threading.Lock()
        self._detector: Optional[FaceDetector] = None
        self._recognizer: Optional[FaceRecognizer] = None
        self._quality_assessor = QualityAssessor()
        self.model_load_ms: Optional[float] = None
        self._model_load_error: Optional[str] = None
        self._models: Optional[BiometricModels] = None

    def _ensure_models_loaded(self) -> None:
        """Load YuNet and SFace once per adapter instance."""
        if self._detector is not None and self._recognizer is not None:
            return
        if self._model_load_error is not None:
            raise RuntimeError(self._model_load_error)

        t0 = time.perf_counter()
        try:
            self._detector = FaceDetector(self.yunet_model_path)
            self._recognizer = FaceRecognizer(self.sface_model_path)
            self.model_load_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        except Exception as exc:
            self._model_load_error = f"AI model initialization failed ({type(exc).__name__})."
            logger.exception("Failed to initialize AI models")
            raise RuntimeError(self._model_load_error) from exc

    @staticmethod
    def _passive_unavailable() -> ComponentCheckResult:
        return ComponentCheckResult(
            status="UNAVAILABLE",
            measurable=False,
            score=None,
            detail="Passive anti-spoofing weights held pending commercial license review.",
        )

    @classmethod
    def _unavailable_liveness(cls) -> tuple[ComponentCheckResult, ComponentCheckResult]:
        return (
            cls._passive_unavailable(),
            ComponentCheckResult(
                status="NOT_IMPLEMENTED",
                measurable=False,
                score=None,
                detail="Temporal liveness is not implemented for still-image fixtures.",
            ),
        )

    def _error_response(
        self,
        status: str,
        reason: str,
        detail: str,
        latency_ms: float = 0.0,
        temporal: Optional[ComponentCheckResult] = None,
    ) -> VerificationOutcomeResponse:
        passive, default_temporal = self._unavailable_liveness()
        return VerificationOutcomeResponse(
            verification_id=_new_verification_id(),
            overall_status=status,  # type: ignore[arg-type]
            face_detection=_not_measurable(detail),
            image_quality=_not_measurable(detail),
            identity_similarity=_not_measurable(detail),
            passive_anti_spoofing=passive,
            temporal_liveness=temporal or default_temporal,
            reason=reason,
            ai_latency_ms=round(latency_ms, 2),
            executed_at=datetime.now(timezone.utc),
        )

    def _match_pair(
        self,
        img_doc: np.ndarray,
        img_selfie: np.ndarray,
        passive: ComponentCheckResult,
        temporal: ComponentCheckResult,
        t_start: float,
        selfie_label: str,
    ) -> tuple[
        Optional[VerificationOutcomeResponse],
        Optional[ComponentCheckResult],
        Optional[ComponentCheckResult],
        Optional[float],
        Optional[np.ndarray],
    ]:
        """Shared detection -> quality -> embedding -> cosine step.

        Returns (early_outcome, detection_component, quality_component, cosine, selfie_embedding). When
        `early_outcome` is not None the pipeline stopped and that outcome must be returned.
        Must be called with `self._lock` held and models loaded.
        """
        assert self._detector is not None and self._recognizer is not None
        pair_res = match_image_pair(
            image_a=img_doc,
            image_b=img_selfie,
            detector=self._detector,
            recognizer=self._recognizer,
            target_size=(640, 640),
            resize_mode="aspect_dynamic",
            quality_assessor=self._quality_assessor,
            allow_unacceptable_quality=False,
        )
        total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

        def outcome(status: str, det: ComponentCheckResult, qual: ComponentCheckResult, ident: ComponentCheckResult, reason: str) -> VerificationOutcomeResponse:
            return VerificationOutcomeResponse(
                verification_id=_new_verification_id(),
                overall_status=status,  # type: ignore[arg-type]
                face_detection=det,
                image_quality=qual,
                identity_similarity=ident,
                passive_anti_spoofing=passive,
                temporal_liveness=temporal,
                reason=reason,
                ai_latency_ms=total_ms,
                executed_at=datetime.now(timezone.utc),
            )

        if pair_res.status == "DETECTION_FAILED":
            det_fail = ComponentCheckResult(
                status="FAIL", measurable=True, score=None, detail=pair_res.error or "Face detection failed."
            )
            skipped = _not_measurable("Skipped due to detection failure.")
            return outcome("INSUFFICIENT_EVIDENCE", det_fail, skipped, skipped, "DETECTION_FAILED"), None, None, None, None

        det_ok = ComponentCheckResult(
            status="PASS",
            measurable=True,
            score=round(
                min(
                    pair_res.detection_a.selected_face.score,  # type: ignore[union-attr]
                    pair_res.detection_b.selected_face.score,  # type: ignore[union-attr]
                ),
                4,
            ),
            detail=f"Single face detected in both ID portrait and {selfie_label}.",
        )

        qa, qb = pair_res.quality_a, pair_res.quality_b
        if (
            pair_res.status == "QUALITY_REJECTED"
            or (qa and qa.decision == "RETAKE_REQUIRED")
            or (qb and qb.decision == "RETAKE_REQUIRED")
        ):
            reasons = (qa.reasons if qa else []) + (qb.reasons if qb else [])
            qual_fail = ComponentCheckResult(
                status="FAIL", measurable=True, score=None, detail="; ".join(reasons) or "Image quality unacceptable."
            )
            return (
                outcome(
                    "INSUFFICIENT_EVIDENCE",
                    det_ok,
                    qual_fail,
                    _not_measurable("Skipped due to unacceptable image quality."),
                    "QUALITY_RETAKE_REQUIRED",
                ),
                None,
                None,
                None,
                None,
            )

        qual_status = "WARNING" if ((qa and qa.decision == "REVIEW") or (qb and qb.decision == "REVIEW")) else "PASS"
        qual_comp = ComponentCheckResult(
            status=qual_status,  # type: ignore[arg-type]
            measurable=True,
            score=None,
            detail=f"doc={qa.decision if qa else 'N/A'}, selfie={qb.decision if qb else 'N/A'}",
        )

        if pair_res.status in ("RECOGNITION_FAILED", "MATCHING_FAILED") or pair_res.cosine_similarity is None:
            ident_fail = ComponentCheckResult(
                status="FAIL", measurable=False, score=None, detail=pair_res.error or "Recognition/matching error."
            )
            return outcome("PROCESSING_ERROR", det_ok, qual_comp, ident_fail, pair_res.status), None, None, None, None

        selfie_embedding = (
            pair_res.embedding_b.embedding
            if pair_res.embedding_b is not None and pair_res.embedding_b.embedding is not None
            else None
        )
        return None, det_ok, qual_comp, round(float(pair_res.cosine_similarity), 4), selfie_embedding

    def _load_document_image(self, document_metadata: dict[str, Any]) -> np.ndarray:
        return self.fixture_registry.load_fixture_image(str(document_metadata.get("front_fixture_ref", "")))

    def verify_session(
        self,
        session_id: str,
        document_metadata: dict[str, Any],
        capture_metadata: dict[str, Any],
    ) -> VerificationOutcomeResponse:
        t_start = time.perf_counter()
        passive, temporal = self._unavailable_liveness()

        if not self.fixtures_enabled:
            logger.warning("Rejected fixture-based verification while fixtures are disabled (session %s)", session_id)
            return self._error_response(
                "PROCESSING_ERROR",
                "BIOMETRIC_FIXTURES_DISABLED",
                "Fixture-based biometric verification is disabled in this environment.",
                latency_ms=(time.perf_counter() - t_start) * 1000.0,
            )

        selfie_ref = str(capture_metadata.get("selfie_with_id_ref", ""))
        try:
            img_doc = self._load_document_image(document_metadata)
            img_selfie = self.fixture_registry.load_fixture_image(selfie_ref)
        except FixtureError as exc:
            logger.warning("Fixture validation failed for session %s: %s", session_id, exc.code)
            return self._error_response(
                "INSUFFICIENT_EVIDENCE",
                exc.code,
                exc.message,
                latency_ms=(time.perf_counter() - t_start) * 1000.0,
            )

        try:
            with self._lock:
                self._ensure_models_loaded()
                early, det_ok, qual_comp, sim_score, _ = self._match_pair(
                    img_doc, img_selfie, passive, temporal, t_start, "selfie fixture"
                )
        except Exception as exc:
            logger.exception("AI verification error for session %s", session_id)
            return self._error_response(
                "PROCESSING_ERROR",
                "AI_PROCESSING_ERROR",
                str(exc) if isinstance(exc, RuntimeError) else "Unexpected AI inference failure.",
                latency_ms=(time.perf_counter() - t_start) * 1000.0,
            )
        if early is not None:
            return early
        assert det_ok is not None and qual_comp is not None and sim_score is not None

        # Technical pipeline succeeded; NO production threshold or liveness -> EVIDENCE_COLLECTED (routes to MANUAL_REVIEW)
        return VerificationOutcomeResponse(
            verification_id=_new_verification_id(),
            overall_status="EVIDENCE_COLLECTED",
            face_detection=det_ok,
            image_quality=qual_comp,
            identity_similarity=ComponentCheckResult(
                status="PASS",
                measurable=True,
                score=sim_score,
                detail="Cosine similarity computed (no production threshold applied).",
            ),
            passive_anti_spoofing=passive,
            temporal_liveness=temporal,
            reason="EVIDENCE_COLLECTED_LIVENESS_UNAVAILABLE",
            ai_latency_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
            executed_at=datetime.now(timezone.utc),
        )

    # ------------------------------------------------------------------ staged pipeline (DEC-019)

    def _biometric_models(self) -> BiometricModels:
        """Wrap the loaded detector/recognizer and (if available) the MiniFASNet PAD ensemble.

        A missing PAD model never prevents start-up: the pipeline then fails closed with
        RETRY / PAD_UNAVAILABLE for every liveness decision.
        """
        assert self._detector is not None and self._recognizer is not None
        if self._models is None:
            pad: Optional[PassiveAntiSpoofing] = None
            if self.cfg.pad_enabled:
                try:
                    pad = PassiveAntiSpoofing(self.cfg.pad_model_dir)
                except (FileNotFoundError, cv2.error):
                    logger.warning("Passive anti-spoofing model unavailable; liveness will fail closed.")
            self._models = BiometricModels(
                detector=self._detector,
                recognizer=self._recognizer,
                selfie_quality=self._quality_assessor,
                document_quality=document_quality_assessor(),
                pad=pad,
                reproducibility=capture_reproducibility_metadata(
                    self.cfg.pad_model_dir,
                    pad_enabled=pad is not None,
                ),
            )
        return self._models

    def _policy(self) -> DecisionPolicy:
        return DecisionPolicy(
            match_threshold=self.cfg.identity_match_threshold,
            liveness_threshold=self.cfg.liveness_score_threshold,
            minimum_quality=self.cfg.minimum_quality_score,
        )

    @staticmethod
    def _stage(result: PipelineResult, branch: str, stage: str) -> Optional[StageRecord]:
        for record in result.stages:
            if record.branch == branch and record.stage == stage:
                return record
        return None

    def _components(
        self, result: PipelineResult
    ) -> tuple[ComponentCheckResult, ComponentCheckResult, ComponentCheckResult, ComponentCheckResult, ComponentCheckResult]:
        """Client-facing component view. Scores are NEVER exposed (admin portal only)."""
        d = result.decision
        detections = [r for r in result.stages if r.stage == "face_detection"]
        live_detected = self._stage(result, "live", "face_detection") is not None
        det_ok = live_detected and all(r.status == "OK" for r in detections)
        face_detection = ComponentCheckResult(
            status="PASS" if det_ok else "FAIL" if d.reason.endswith("NO_FACE") else "NOT_MEASURABLE",
            measurable=det_ok or d.reason.endswith("NO_FACE"),
            detail="Face detected on the ID portrait and the live frame." if det_ok else "Face detection incomplete.",
        )
        if d.quality_score is None:
            image_quality = _not_measurable("Quality could not be assessed.")
        else:
            q_status = "PASS" if d.quality_score >= 1.0 else "WARNING" if d.quality_score >= self.cfg.minimum_quality_score else "FAIL"
            image_quality = ComponentCheckResult(status=q_status, measurable=True, detail="Document and selfie quality profiles.")  # type: ignore[arg-type]
        if d.face_similarity is None:
            identity = _not_measurable("Face comparison was not reached.")
        else:
            identity = ComponentCheckResult(
                status="PASS" if d.face_similarity >= self.cfg.identity_match_threshold else "FAIL",
                measurable=True,
                detail="Cosine similarity vs configured threshold (uncalibrated vendor default).",
            )
        if d.liveness_score is None:
            passive = ComponentCheckResult(
                status="UNAVAILABLE" if d.reason == "PAD_UNAVAILABLE" else "NOT_MEASURABLE",
                measurable=False,
                detail=_PAD_NOTE,
                method=PASSIVE_PAD_METHOD,
            )
        else:
            passive = ComponentCheckResult(
                status="PASS" if d.liveness_score >= self.cfg.liveness_score_threshold else "FAIL",
                measurable=True,
                detail=_PAD_NOTE,
                method=PASSIVE_PAD_METHOD,
            )
        challenge_stage = self._stage(result, "live", "active_challenge")
        if challenge_stage is None:
            temporal = _not_measurable("Head-turn challenge not evaluated.")
        elif challenge_stage.detail == "PASS":
            temporal = ComponentCheckResult(status="PASS", measurable=True,
                                            detail=f"Head-turn challenge satisfied. {_WEAK_LIVENESS_NOTE}",
                                            method=ACTIVE_CHALLENGE_METHOD)
        elif challenge_stage.detail == "FAIL":
            codes = ", ".join(challenge_stage.data.get("reason_codes") or []) or "none"
            temporal = ComponentCheckResult(status="FAIL", measurable=True,
                                            detail=f"Head-turn challenge not satisfied (reasons: {codes}). {_WEAK_LIVENESS_NOTE}",
                                            method=ACTIVE_CHALLENGE_METHOD)
        else:
            codes = ", ".join(challenge_stage.data.get("reason_codes") or []) or "none"
            temporal = ComponentCheckResult(status="NOT_MEASURABLE", measurable=False,
                                            detail=f"Challenge could not be evaluated (reasons: {codes}).",
                                            method=ACTIVE_CHALLENGE_METHOD)
        return face_detection, image_quality, identity, passive, temporal

    def _public_outcome(self, result: PipelineResult, *, step_up: bool) -> tuple[str, str]:
        """Map the engine decision (spec reasons) to the stable public API status/reason codes."""
        reason = result.decision.reason
        auto = self.cfg.liveness_policy == "active_challenge"
        retry = "RETRY" if step_up else "INSUFFICIENT_EVIDENCE"
        if reason.startswith("LIVENESS_FAIL:"):
            return "REJECTED", "LIVENESS_CHALLENGE_FAILED"
        if reason == "LIVENESS_FAIL":
            if not auto:
                # strict_pad: the uncalibrated passive score never auto-rejects; a human decides.
                return ("REJECTED", "PAD_REQUIRED") if step_up else ("EVIDENCE_COLLECTED", "EVIDENCE_COLLECTED_AUTO_DECISION_DISABLED")
            return "REJECTED", "PASSIVE_LIVENESS_FAILED"
        if result.decision.decision == "RETRY":
            if reason in ("PAD_UNAVAILABLE", "PAD_ERROR"):
                return ("RETRY" if step_up else "PROCESSING_ERROR"), "PAD_UNAVAILABLE"
            if reason == "LOW_QUALITY":
                return retry, "QUALITY_RETAKE_REQUIRED"
            if reason in ("ID_NO_FACE", "ID_AMBIGUOUS_MULTIPLE_FACES", "ID_FACE_TOO_LARGE_FOR_DOCUMENT"):
                return retry, "DETECTION_FAILED"
            if reason.startswith("ID_") or reason == "MATCHING_FAILED" or reason.endswith(("_FAILED", "_ERROR")):
                return ("RETRY" if step_up else "PROCESSING_ERROR"), "AI_PROCESSING_ERROR"
            return retry, "LIVENESS_EVIDENCE_INSUFFICIENT"
        if not auto:
            # strict_pad: no automatic approval (or identity rejection) without a calibrated, cleared PAD.
            return ("REJECTED", "PAD_REQUIRED") if step_up else ("EVIDENCE_COLLECTED", "EVIDENCE_COLLECTED_AUTO_DECISION_DISABLED")
        if reason == "FACE_MISMATCH":
            return "REJECTED", "IDENTITY_MISMATCH"
        if result.decision.quality_score is not None and result.decision.quality_score < 1.0 and not step_up:
            # A quality WARNING never auto-approves onboarding: a reviewer decides (pre-DEC-019 behaviour).
            return "EVIDENCE_COLLECTED", "QUALITY_REVIEW_REQUIRED"
        return ("APPROVED", "STEP_UP_APPROVED_ACTIVE_CHALLENGE_POLICY") if step_up else ("APPROVED", "APPROVED_ACTIVE_CHALLENGE_POLICY")

    def verify_active_challenge_session(
        self,
        session_id: str,
        document_metadata: dict[str, Any],
        video_path: Path,
        expected_sequence: Sequence[str],
        document_path: Optional[Path] = None,
    ) -> VerificationOutcomeResponse:
        """Spec section 7 pipeline: ID portrait vs best frame of the head-turn challenge video.

        `document_path` is the privately stored uploaded ID front image (DEC-017). Without it the
        ID portrait falls back to the allowlisted fixture named in `document_metadata`.
        """
        t_start = time.perf_counter()

        def elapsed() -> float:
            return (time.perf_counter() - t_start) * 1000.0

        if document_path is not None:
            img_doc, _ = load_image(document_path)
            if img_doc is None:
                logger.warning("Uploaded document image unusable for session %s", session_id)
                return self._error_response(
                    "INSUFFICIENT_EVIDENCE", "DOCUMENT_IMAGE_UNREADABLE",
                    "The uploaded ID document image could not be decoded.", latency_ms=elapsed(),
                )
        elif not self.fixtures_enabled:
            logger.warning("Rejected active-challenge verification while fixtures are disabled (session %s)", session_id)
            return self._error_response(
                "PROCESSING_ERROR", "BIOMETRIC_FIXTURES_DISABLED",
                "ID document fixtures are disabled in this environment.", latency_ms=elapsed(),
            )
        else:
            try:
                img_doc = self._load_document_image(document_metadata)
            except FixtureError as exc:
                logger.warning("Document fixture validation failed for session %s: %s", session_id, exc.code)
                return self._error_response("INSUFFICIENT_EVIDENCE", exc.code, exc.message, latency_ms=elapsed())

        try:
            with self._lock:
                self._ensure_models_loaded()
                result = run_kyc_pipeline(img_doc, video_path, expected_sequence, self._biometric_models(), self._policy())
        except Exception as exc:
            logger.exception("Biometric pipeline error for session %s", session_id)
            return self._error_response(
                "PROCESSING_ERROR", "AI_PROCESSING_ERROR",
                str(exc) if isinstance(exc, RuntimeError) else "Unexpected AI inference failure.", latency_ms=elapsed(),
            )

        status, reason = self._public_outcome(result, step_up=False)
        face_detection, image_quality, identity, passive, temporal = self._components(result)
        outcome = VerificationOutcomeResponse(
            verification_id=_new_verification_id(),
            overall_status=status,  # type: ignore[arg-type]
            face_detection=face_detection,
            image_quality=image_quality,
            identity_similarity=identity,
            passive_anti_spoofing=passive,
            temporal_liveness=temporal,
            reason=reason,
            ai_latency_ms=round(elapsed(), 2),
            executed_at=datetime.now(timezone.utc),
        )
        # Liveness fallback: allow dashboard access when temporal liveness fails
        outcome.allow_dashboard = (temporal.status == "FAIL")
        outcome.pipeline_result = result.to_dict()  # server-only (spec JSON with scores and stages)
        if status != "PROCESSING_ERROR" and result.live_embedding is not None:
            # Server-only: averaged frontal-frame embedding, persisted as the template on dossier submit
            # (or held safely while the session is in MANUAL_REVIEW and purged on reject/expiry).
            outcome.enrollment_embedding = np.asarray(result.live_embedding, dtype=np.float32).reshape(-1).tobytes()
        return outcome

    def verify_step_up(
        self,
        verification_id: str,
        video_path: Path,
        expected_sequence: Sequence[str],
        template_embedding: np.ndarray,
    ) -> "StepUpOutcome":
        """Payment step-up (DEC-017) on the staged pipeline: live challenge frame vs enrolled template."""
        t_start = time.perf_counter()
        now = lambda: datetime.now(timezone.utc)  # noqa: E731
        try:
            with self._lock:
                self._ensure_models_loaded()
                result = run_step_up_pipeline(
                    np.asarray(template_embedding, dtype=np.float32), video_path, expected_sequence,
                    self._biometric_models(), self._policy(),
                )
        except Exception:
            logger.exception("Step-up verification error for %s", verification_id)
            return StepUpOutcome(
                status="RETRY",
                reason="AI_PROCESSING_ERROR",
                temporal_liveness=_not_measurable("Video could not be processed."),
                identity_match=_not_measurable("Skipped: processing error."),
                executed_at=now(),
                latency_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
            )
        status, reason = self._public_outcome(result, step_up=True)
        _, _, identity, passive, temporal = self._components(result)
        identity = ComponentCheckResult(
            status=identity.status,
            measurable=identity.measurable,
            score=None,
            detail="Live face compared with the enrolled template (uncalibrated vendor-default threshold)."
            if identity.measurable else identity.detail,
        )
        return StepUpOutcome(
            status=status,
            reason=reason,
            temporal_liveness=temporal,
            identity_match=identity,
            executed_at=now(),
            latency_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
            passive_anti_spoofing=passive,
            pipeline_result=result.to_dict(),
        )

    def guide_liveness_frame(self, image_bytes: bytes, target_step: str) -> LiveGuidanceResponse:
        """Evaluate one preview frame for real-time UX coaching (never an auth decision)."""
        buf = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(buf, cv2.IMREAD_COLOR) if buf.size > 0 else None
        step = target_step if target_step in ("LEFT", "RIGHT", "CENTER") else "CENTER"
        if frame is None or frame.size == 0:
            return LiveGuidanceResponse(
                face_detected=False,
                face_count=0,
                quality_status="UNKNOWN",
                target_step=step,  # type: ignore[arg-type]
                step_satisfied=False,
                hint="NO_FACE",
                message="Image illisible. Ajustez la caméra.",
            )
        with self._lock:
            self._ensure_models_loaded()
            assert self._detector is not None
            res = evaluate_live_guidance_frame(frame, step, self._detector, self._quality_assessor)  # type: ignore[arg-type]
        return LiveGuidanceResponse(
            face_detected=res.face_detected,
            face_count=res.face_count,
            quality_status=res.quality_status,
            yaw_ratio=res.yaw_ratio,
            detected_pose=res.detected_pose,
            target_step=res.target_step,
            step_satisfied=res.step_satisfied,
            hint=res.hint,
            message=res.message,
            pose_progress=res.pose_progress,
        )

    def validate_document_card(self, image_path: Path, side: str) -> dict[str, Any]:
        """Validate an uploaded ID card/passport image using real YuNet + QualityAssessor.

        Returns real extracted metadata (normalized portrait_bbox, quality, face_score)
        or raises ValueError with a user-facing message when the card is invalid.
        """
        img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        if img is None or img.size == 0:
            raise ValueError("Document illisible. Veuillez reprendre la photo de la carte.")
        h, w = img.shape[:2]
        if side == "front":
            with self._lock:
                self._ensure_models_loaded()
                assert self._detector is not None
                det = self._detector.detect(img, resize_mode="aspect_dynamic")
                if det.status == "NO_FACE" or det.selected_face is None:
                    raise ValueError(
                        "Document invalide : aucun visage détecté sur le recto. Veuillez reprendre la photo de la carte."
                    )
                if det.status == "MULTIPLE_FACES":
                    areas = [max(0.0, float(f.bbox[2]) * float(f.bbox[3])) for f in det.faces]
                    main_area = max(areas) if areas else 0.0
                    if main_area <= 0.0 or any(a > 0.30 * main_area for a in areas if a < main_area):
                        raise ValueError(
                            "Document invalide : plusieurs visages détectés. Cadrez uniquement votre pièce d'identité."
                        )
                    best_idx = max(range(len(det.faces)), key=lambda i: areas[i])
                    from ai.detection.face_detector import DetectionResult

                    det = DetectionResult(
                        status="OK",
                        face_count=1,
                        faces=[det.faces[best_idx]],
                        selected_face=det.faces[best_idx],
                        input_size=det.input_size,
                        resize_mode=det.resize_mode,
                        latency_ms=det.latency_ms,
                    )
                face = det.selected_face
                assert face is not None
                face_area_ratio = (float(face.bbox[2]) * float(face.bbox[3])) / float(max(1, w * h))
                if face_area_ratio > 0.20:
                    raise ValueError(
                        "Document invalide : le visage est trop grand pour une carte. Cadrez toute la carte."
                    )
                qual = document_quality_assessor().assess(img, det)
                if qual.decision == "RETAKE_REQUIRED":
                    raise ValueError(
                        "Photo du document floue ou mal éclairée. Reprenez la photo bien à plat."
                    )
                bx, by, bw, bh = face.bbox
                return {
                    "side": "front",
                    "quality": qual.decision,
                    "face_score": round(float(face.score), 4),
                    "portrait_bbox": [
                        round(max(0.0, float(bx) / w), 4),
                        round(max(0.0, float(by) / h), 4),
                        round(min(1.0, float(bw) / w), 4),
                        round(min(1.0, float(bh) / h), 4),
                    ],
                }

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        mean_luma = float(np.mean(gray))
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if mean_luma < 35.0 or mean_luma > 248.0 or lap_var < 12.0:
            raise ValueError(
                "Verso illisible (flou ou manque de lumière). Reprenez la photo du verso."
            )
        return {
            "side": "back",
            "quality": "ACCEPTABLE",
            "sharpness": round(lap_var, 2),
            "brightness": round(mean_luma, 1),
        }


@dataclass(frozen=True)
class StepUpOutcome:
    status: str  # "APPROVED" | "REJECTED" | "RETRY"
    reason: str
    temporal_liveness: ComponentCheckResult
    identity_match: ComponentCheckResult
    executed_at: datetime
    latency_ms: float
    passive_anti_spoofing: Optional[ComponentCheckResult] = None
    pipeline_result: Optional[dict[str, Any]] = None  # server-only spec JSON (scores + stages)
