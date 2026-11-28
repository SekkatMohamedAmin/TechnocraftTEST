"""Pydantic v2 schemas for the staff review portal API (DEC-020)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class StaffLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=8, max_length=128)
    totp_code: str = Field(..., min_length=6, max_length=6)


class StaffTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    staff_id: str
    username: str
    role: str


class StaffProfileResponse(BaseModel):
    staff_id: str
    username: str
    role: str


class StaffKYCQueueItem(BaseModel):
    session_id: str
    owner_user_id: str
    state: str
    applicant_ref: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    reviewed_by_staff_id: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    review_decision_note: Optional[str] = None
    verification_result: Optional[dict[str, Any]] = None
    pipeline_result: Optional[dict[str, Any]] = None


class StaffAuditEventItem(BaseModel):
    id: str
    session_id: Optional[str] = None
    actor_user_id: Optional[str] = None
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    event_type: str
    from_state: Optional[str] = None
    to_state: Optional[str] = None
    details: Optional[dict[str, Any]] = None
    created_at: datetime


class StaffKYCSessionDetail(StaffKYCQueueItem):
    document_metadata: Optional[dict[str, Any]] = None
    capture_metadata: Optional[dict[str, Any]] = None
    dossier_id: Optional[str] = None
    audit_events: list[StaffAuditEventItem] = Field(default_factory=list)


class StaffDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVE", "REJECT"]
    note: str = Field(..., min_length=3, max_length=500)


class StaffDecisionResponse(BaseModel):
    session_id: str
    state: str
    reviewed_by_staff_id: str
    reviewed_at: datetime
    review_decision_note: str
