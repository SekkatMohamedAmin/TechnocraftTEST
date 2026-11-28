"""Pydantic v2 request and response schemas for KYC session management.

All request models use `extra='forbid'` to reject client-supplied forged fields
such as `{"verified": true}` or `{"state": "BIOMETRIC_APPROVED"}`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr


class StrictRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateSessionRequest(StrictRequestModel):
    applicant_ref: Optional[str] = Field(default=None, max_length=128)


class SubmitDocumentsRequest(StrictRequestModel):
    document_type: str = Field(..., min_length=2, max_length=64)
    front_fixture_ref: str = Field(..., min_length=1, max_length=64)
    back_fixture_ref: str = Field(..., min_length=1, max_length=64)
    document_country: str = Field(default="DZ", min_length=2, max_length=8)


class SubmitCapturesRequest(StrictRequestModel):
    selfie_with_id_ref: str = Field(..., min_length=1, max_length=64)
    live_video_ref: str = Field(..., min_length=1, max_length=64)
    video_duration_seconds: float = Field(..., ge=1.0, le=30.0)
    capture_source: Literal["in_app_camera", "synthetic_fixture"] = "in_app_camera"


class SubmitDossierRequest(StrictRequestModel):
    personal_information: dict[str, Any] = Field(default_factory=dict)


class ComponentCheckResult(BaseModel):
    status: Literal["PASS", "FAIL", "WARNING", "UNAVAILABLE", "NOT_IMPLEMENTED", "NOT_MEASURABLE"]
    measurable: bool
    score: Optional[float] = None
    detail: str
    # Which technique produced this result, e.g. "ACTIVE_CHALLENGE" for temporal_liveness. Additive field.
    method: Optional[str] = None


class VerificationOutcomeResponse(BaseModel):
    verification_id: str
    overall_status: Literal[
        "EVIDENCE_COLLECTED",
        "INSUFFICIENT_EVIDENCE",
        "PROCESSING_ERROR",
        "MANUAL_REVIEW",
        "UNAVAILABLE",
        "APPROVED",
        "REJECTED",
    ]
    face_detection: ComponentCheckResult
    image_quality: ComponentCheckResult
    identity_similarity: ComponentCheckResult
    passive_anti_spoofing: ComponentCheckResult
    temporal_liveness: ComponentCheckResult
    reason: str
    ai_latency_ms: Optional[float] = None
    executed_at: datetime
    # Server-only enrollment embedding (float32 bytes); private attributes are never serialised.
    _enrollment_embedding: Optional[bytes] = PrivateAttr(default=None)
    # Server-only spec-section-6 JSON (scores + stages) for the staff portal; never serialised.
    _pipeline_result: Optional[dict[str, Any]] = PrivateAttr(default=None)

    @property
    def pipeline_result(self) -> Optional[dict[str, Any]]:
        return self._pipeline_result

    @pipeline_result.setter
    def pipeline_result(self, value: Optional[dict[str, Any]]) -> None:
        self._pipeline_result = value

    @property
    def enrollment_embedding(self) -> Optional[bytes]:
        return self._enrollment_embedding

    @enrollment_embedding.setter
    def enrollment_embedding(self, value: Optional[bytes]) -> None:
        self._enrollment_embedding = value


class LivenessChallengeResponse(BaseModel):
    """Server-issued head-turn challenge. The client records ONE video performing these steps in order.

    Step semantics are in image coordinates of the uploaded (non-mirrored) video frames:
    LEFT = nose moves toward the image's left edge, RIGHT = toward the right edge, CENTER = facing camera.
    The recording must begin facing the camera (CENTER).
    """

    session_id: str
    challenge_id: str
    steps: list[Literal["LEFT", "RIGHT", "CENTER"]]
    issued_at: datetime
    expires_at: datetime
    attempt: int
    max_attempts: int
    max_video_bytes: int
    accepted_content_types: list[str]
    liveness_method: Literal["ACTIVE_CHALLENGE"] = "ACTIVE_CHALLENGE"
    limitations: str = (
        "Active head-turn challenge is weak liveness evidence. It is NOT presentation-attack detection "
        "and does not defeat high-quality replays, masks, deepfakes, or camera injection."
    )


class KYCSessionResponse(BaseModel):
    session_id: str
    owner_user_id: str
    state: str
    applicant_ref: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    permitted_next_actions: list[str]
    document_metadata: Optional[dict[str, Any]] = None
    capture_metadata: Optional[dict[str, Any]] = None
    verification_result: Optional[dict[str, Any]] = None
    dossier_id: Optional[str] = None


class SubmitDossierResponse(BaseModel):
    session_id: str
    dossier_id: str
    state: str
    submitted_at: datetime
    biometric_enrolled: bool = False
    user_id: Optional[str] = None
    customer_number: Optional[str] = None
    access_token: Optional[str] = None
    expires_in: Optional[int] = None


class LiveGuidanceResponse(BaseModel):
    """Real-time UX coaching feedback for a single preview frame (not authoritative)."""

    face_detected: bool
    face_count: int
    quality_status: Literal["ACCEPTABLE", "REVIEW", "RETAKE_REQUIRED", "UNKNOWN"]
    yaw_ratio: Optional[float] = None
    detected_pose: Optional[str] = None
    target_step: Literal["LEFT", "RIGHT", "CENTER"]
    step_satisfied: bool
    hint: str
    message: str
    pose_progress: float = 0.0
