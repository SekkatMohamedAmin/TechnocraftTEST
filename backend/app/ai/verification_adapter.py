"""AI verification adapter isolating FastAPI from ai/ implementation details.

Reuses application-level FaceDetector, QualityAssessor, and FaceRecognizer
instances (loaded once, never per request) behind a sequential CPU lock.

Two evidence paths:
- `verify_session` (fixture still images): passive anti-spoofing UNAVAILABLE and temporal
  liveness NOT_IMPLEMENTED, so it NEVER returns APPROVED.
- `verify_active_challenge_session` (server-issued head-turn challenge video, DEC-015): the
  selfie reference frame is taken from the challenge video itself. Passive anti-spoofing stays
  UNAVAILABLE. APPROVED is only possible when `Settings.liveness_policy == "active_challenge"`,
  and it is labelled as weak liveness, never as presentation-attack detection.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Protocol, Sequence

import numpy as np

from ai.detection.face_detector import FaceDetector
from ai.liveness.active_challenge import ActiveChallengeResult, evaluate_active_challenge
from ai.pipeline.match_experiment import match_image_pair
from ai.quality.quality_assessor import QualityAssessor
from ai.recognition.face_recognizer import FaceRecognizer
from app.ai.fixture_registry import FixtureError, FixtureRegistry
from app.core.config import Settings, settings as default_settings
from app.schemas.kyc import ComponentCheckResult, VerificationOutcomeResponse

logger = logging.getLogger(__name__)

ACTIVE_CHALLENGE_METHOD = "ACTIVE_CHALLENGE"
_WEAK_LIVENESS_NOTE = "Weak liveness (active challenge-response); NOT presentation-attack detection."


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
    ) -> tuple[Optional[VerificationOutcomeResponse], Optional[ComponentCheckResult], Optional[ComponentCheckResult], Optional[float]]:
        """Shared detection -> quality -> embedding -> cosine step.

        Returns (early_outcome, detection_component, quality_component, cosine). When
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
            return outcome("INSUFFICIENT_EVIDENCE", det_fail, skipped, skipped, "DETECTION_FAILED"), None, None, None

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
            return outcome("PROCESSING_ERROR", det_ok, qual_comp, ident_fail, pair_res.status), None, None, None

        return None, det_ok, qual_comp, round(float(pair_res.cosine_similarity), 4)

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
                early, det_ok, qual_comp, sim_score = self._match_pair(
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

    @staticmethod
    def _challenge_component(result: ActiveChallengeResult) -> ComponentCheckResult:
        # The observed pose sequence and yaw metrics are deliberately NOT returned to clients
        # (they would act as a tuning oracle for spoof attempts); only coarse reason codes are.
        codes = ", ".join(result.reason_codes) or "none"
        if result.status == "PASS":
            return ComponentCheckResult(
                status="PASS",
                measurable=True,
                score=None,
                detail=f"Head-turn challenge satisfied. {_WEAK_LIVENESS_NOTE}",
                method=ACTIVE_CHALLENGE_METHOD,
            )
        if result.status == "FAIL":
            return ComponentCheckResult(
                status="FAIL",
                measurable=True,
                score=None,
                detail=f"Head-turn challenge not satisfied (reasons: {codes}). {_WEAK_LIVENESS_NOTE}",
                method=ACTIVE_CHALLENGE_METHOD,
            )
        return ComponentCheckResult(
            status="NOT_MEASURABLE",
            measurable=False,
            score=None,
            detail=f"Challenge could not be evaluated (reasons: {codes}).",
            method=ACTIVE_CHALLENGE_METHOD,
        )

    def verify_active_challenge_session(
        self,
        session_id: str,
        document_metadata: dict[str, Any],
        video_path: Path,
        expected_sequence: Sequence[str],
    ) -> VerificationOutcomeResponse:
        """Evaluate the challenge video, then match the ID portrait to a frontal frame from that video."""
        t_start = time.perf_counter()
        passive = self._passive_unavailable()

        def elapsed() -> float:
            return (time.perf_counter() - t_start) * 1000.0

        if not self.fixtures_enabled:
            # The ID document image is still a server-allowlisted fixture (document upload not yet implemented).
            logger.warning("Rejected active-challenge verification while fixtures are disabled (session %s)", session_id)
            return self._error_response(
                "PROCESSING_ERROR",
                "BIOMETRIC_FIXTURES_DISABLED",
                "ID document fixtures are disabled in this environment.",
                latency_ms=elapsed(),
            )

        try:
            img_doc = self._load_document_image(document_metadata)
        except FixtureError as exc:
            logger.warning("Document fixture validation failed for session %s: %s", session_id, exc.code)
            return self._error_response("INSUFFICIENT_EVIDENCE", exc.code, exc.message, latency_ms=elapsed())

        try:
            with self._lock:
                self._ensure_models_loaded()
                assert self._detector is not None and self._recognizer is not None
                challenge = evaluate_active_challenge(
                    video_path,
                    expected_sequence,
                    detector=self._detector,
                    recognizer=self._recognizer,
                    quality_assessor=self._quality_assessor,
                )
                temporal = self._challenge_component(challenge)
                if challenge.status != "PASS" or challenge.reference_frame is None:
                    early: Optional[VerificationOutcomeResponse] = None
                    det_ok = qual_comp = None
                    sim_score: Optional[float] = None
                else:
                    early, det_ok, qual_comp, sim_score = self._match_pair(
                        img_doc, challenge.reference_frame, passive, temporal, t_start, "challenge video frame"
                    )
        except Exception as exc:
            logger.exception("Active-challenge verification error for session %s", session_id)
            return self._error_response(
                "PROCESSING_ERROR",
                "AI_PROCESSING_ERROR",
                str(exc) if isinstance(exc, RuntimeError) else "Unexpected AI inference failure.",
                latency_ms=elapsed(),
            )

        if challenge.status == "FAIL":
            return self._error_response(
                "REJECTED", "LIVENESS_CHALLENGE_FAILED", "Skipped: liveness challenge failed.", elapsed(), temporal
            )
        if challenge.status == "PROCESSING_ERROR":
            return self._error_response(
                "PROCESSING_ERROR", "LIVENESS_VIDEO_PROCESSING_ERROR", "Skipped: video could not be processed.", elapsed(), temporal
            )
        if challenge.status != "PASS" or challenge.reference_frame is None:
            return self._error_response(
                "INSUFFICIENT_EVIDENCE",
                "LIVENESS_EVIDENCE_INSUFFICIENT",
                "Skipped: insufficient liveness evidence.",
                elapsed(),
                temporal,
            )
        if early is not None:
            return early
        assert det_ok is not None and qual_comp is not None and sim_score is not None

        threshold = self.cfg.identity_match_threshold
        identity_pass = sim_score >= threshold
        identity = ComponentCheckResult(
            status="PASS" if identity_pass else "FAIL",
            measurable=True,
            score=sim_score,
            detail=(
                f"Cosine similarity vs threshold {threshold} (OpenCV SFace vendor default; "
                "NOT calibrated on the target population)."
            ),
        )
        policy_allows_auto_decision = self.cfg.liveness_policy == "active_challenge"
        if not policy_allows_auto_decision:
            status, reason = "EVIDENCE_COLLECTED", "EVIDENCE_COLLECTED_PAD_UNAVAILABLE"
        elif not identity_pass:
            status, reason = "REJECTED", "IDENTITY_MISMATCH"
        elif qual_comp.status != "PASS":
            status, reason = "EVIDENCE_COLLECTED", "QUALITY_REVIEW_REQUIRED"
        else:
            status, reason = "APPROVED", "APPROVED_ACTIVE_CHALLENGE_POLICY"

        return VerificationOutcomeResponse(
            verification_id=_new_verification_id(),
            overall_status=status,  # type: ignore[arg-type]
            face_detection=det_ok,
            image_quality=qual_comp,
            identity_similarity=identity,
            passive_anti_spoofing=passive,
            temporal_liveness=temporal,
            reason=reason,
            ai_latency_ms=round(elapsed(), 2),
            executed_at=datetime.now(timezone.utc),
        )
