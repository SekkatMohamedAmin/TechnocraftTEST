"""AI verification adapter isolating FastAPI from ai/ implementation details.

Reuses application-level FaceDetector, QualityAssessor, and FaceRecognizer
instances (loaded once, never per request) behind a sequential CPU lock.
Explicitly reports passive anti-spoofing as UNAVAILABLE and temporal liveness
as NOT_IMPLEMENTED, and NEVER returns APPROVED in Milestone 3B.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Protocol

from ai.detection.face_detector import FaceDetector
from ai.pipeline.match_experiment import match_image_pair
from ai.quality.quality_assessor import QualityAssessor
from ai.recognition.face_recognizer import FaceRecognizer
from backend.app.ai.fixture_registry import FixtureError, FixtureRegistry
from backend.app.core.config import settings
from backend.app.schemas.kyc import ComponentCheckResult, VerificationOutcomeResponse

logger = logging.getLogger(__name__)


class VerificationAdapter(Protocol):
    """Protocol for biometric verification backends."""

    def verify_session(
        self,
        session_id: str,
        document_metadata: dict[str, Any],
        capture_metadata: dict[str, Any],
    ) -> VerificationOutcomeResponse:
        ...


class RealAIVerificationAdapter:
    """Bridges FastAPI KYC sessions to standalone ai/ YuNet + Quality + SFace modules."""

    def __init__(
        self,
        fixture_registry: Optional[FixtureRegistry] = None,
        yunet_model_path: Optional[Path] = None,
        sface_model_path: Optional[Path] = None,
        fixtures_enabled: Optional[bool] = None,
    ) -> None:
        self.fixtures_enabled = (
            settings.biometric_fixtures_enabled if fixtures_enabled is None else fixtures_enabled
        )
        self.fixture_registry = fixture_registry or FixtureRegistry(
            base_dir=settings.fixtures_dir,
            max_bytes=settings.max_fixture_bytes,
        )
        self.yunet_model_path = yunet_model_path or settings.yunet_model_path
        self.sface_model_path = sface_model_path or settings.sface_model_path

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
    def _unavailable_liveness() -> tuple[ComponentCheckResult, ComponentCheckResult]:
        return (
            ComponentCheckResult(
                status="UNAVAILABLE",
                measurable=False,
                score=None,
                detail="Passive anti-spoofing weights held pending commercial license review.",
            ),
            ComponentCheckResult(
                status="NOT_IMPLEMENTED",
                measurable=False,
                score=None,
                detail="Temporal liveness is not implemented.",
            ),
        )

    def _error_response(self, status: str, reason: str, detail: str, latency_ms: float = 0.0) -> VerificationOutcomeResponse:
        passive, temporal = self._unavailable_liveness()
        return VerificationOutcomeResponse(
            verification_id=f"ver_{uuid.uuid4().hex[:12]}",
            overall_status=status,  # type: ignore[arg-type]
            face_detection=ComponentCheckResult(status="NOT_MEASURABLE", measurable=False, score=None, detail=detail),
            image_quality=ComponentCheckResult(status="NOT_MEASURABLE", measurable=False, score=None, detail=detail),
            identity_similarity=ComponentCheckResult(status="NOT_MEASURABLE", measurable=False, score=None, detail=detail),
            passive_anti_spoofing=passive,
            temporal_liveness=temporal,
            reason=reason,
            ai_latency_ms=round(latency_ms, 2),
            executed_at=datetime.now(timezone.utc),
        )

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

        doc_ref = str(document_metadata.get("front_fixture_ref", ""))
        selfie_ref = str(capture_metadata.get("selfie_with_id_ref", ""))

        try:
            img_doc = self.fixture_registry.load_fixture_image(doc_ref)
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
        except Exception as exc:
            logger.exception("AI verification error for session %s", session_id)
            return self._error_response(
                "PROCESSING_ERROR",
                "AI_PROCESSING_ERROR",
                str(exc) if isinstance(exc, RuntimeError) else "Unexpected AI inference failure.",
                latency_ms=(time.perf_counter() - t_start) * 1000.0,
            )

        total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

        # Detection failed
        if pair_res.status == "DETECTION_FAILED":
            det_status = "FAIL"
            det_detail = pair_res.error or "Face detection failed."
            return VerificationOutcomeResponse(
                verification_id=f"ver_{uuid.uuid4().hex[:12]}",
                overall_status="INSUFFICIENT_EVIDENCE",
                face_detection=ComponentCheckResult(status=det_status, measurable=True, score=None, detail=det_detail),
                image_quality=ComponentCheckResult(status="NOT_MEASURABLE", measurable=False, score=None, detail="Skipped due to detection failure."),
                identity_similarity=ComponentCheckResult(status="NOT_MEASURABLE", measurable=False, score=None, detail="Skipped due to detection failure."),
                passive_anti_spoofing=passive,
                temporal_liveness=temporal,
                reason="DETECTION_FAILED",
                ai_latency_ms=total_ms,
                executed_at=datetime.now(timezone.utc),
            )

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
            detail="Single face detected in both ID portrait and selfie fixture.",
        )

        # Quality assessment mapping
        qa, qb = pair_res.quality_a, pair_res.quality_b
        if pair_res.status == "QUALITY_REJECTED" or (qa and qa.decision == "RETAKE_REQUIRED") or (qb and qb.decision == "RETAKE_REQUIRED"):
            reasons = (qa.reasons if qa else []) + (qb.reasons if qb else [])
            return VerificationOutcomeResponse(
                verification_id=f"ver_{uuid.uuid4().hex[:12]}",
                overall_status="INSUFFICIENT_EVIDENCE",
                face_detection=det_ok,
                image_quality=ComponentCheckResult(
                    status="FAIL",
                    measurable=True,
                    score=None,
                    detail="; ".join(reasons) or "Image quality unacceptable.",
                ),
                identity_similarity=ComponentCheckResult(status="NOT_MEASURABLE", measurable=False, score=None, detail="Skipped due to unacceptable image quality."),
                passive_anti_spoofing=passive,
                temporal_liveness=temporal,
                reason="QUALITY_RETAKE_REQUIRED",
                ai_latency_ms=total_ms,
                executed_at=datetime.now(timezone.utc),
            )

        qual_status = "WARNING" if ((qa and qa.decision == "REVIEW") or (qb and qb.decision == "REVIEW")) else "PASS"
        qual_comp = ComponentCheckResult(
            status=qual_status,  # type: ignore[arg-type]
            measurable=True,
            score=None,
            detail=f"doc={qa.decision if qa else 'N/A'}, selfie={qb.decision if qb else 'N/A'}",
        )

        # Recognition or matching failure
        if pair_res.status in ("RECOGNITION_FAILED", "MATCHING_FAILED") or pair_res.cosine_similarity is None:
            return VerificationOutcomeResponse(
                verification_id=f"ver_{uuid.uuid4().hex[:12]}",
                overall_status="PROCESSING_ERROR",
                face_detection=det_ok,
                image_quality=qual_comp,
                identity_similarity=ComponentCheckResult(status="FAIL", measurable=False, score=None, detail=pair_res.error or "Recognition/matching error."),
                passive_anti_spoofing=passive,
                temporal_liveness=temporal,
                reason=pair_res.status,
                ai_latency_ms=total_ms,
                executed_at=datetime.now(timezone.utc),
            )

        # Technical pipeline succeeded; NO production threshold or liveness -> EVIDENCE_COLLECTED (routes to MANUAL_REVIEW)
        sim_score = round(float(pair_res.cosine_similarity), 4)
        return VerificationOutcomeResponse(
            verification_id=f"ver_{uuid.uuid4().hex[:12]}",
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
            ai_latency_ms=total_ms,
            executed_at=datetime.now(timezone.utc),
        )
