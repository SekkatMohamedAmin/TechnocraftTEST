"""Pydantic v2 schemas for the production Staff Review Portal API (DEC-020)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

StaffRole = Literal["ADMIN", "SUPERVISOR", "REVIEWER", "AUDITOR"]
StaffDepartment = Literal["KYC_OPERATIONS", "COMPLIANCE", "FRAUD_RISK", "IT_ADMIN"]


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
    department: str = "KYC_OPERATIONS"
    wilaya_scope: str = "ALL"
    clearance_level: int = 2
    permissions: list[str] = Field(default_factory=list)


class StaffProfileResponse(BaseModel):
    staff_id: str
    username: str
    role: str
    department: str = "KYC_OPERATIONS"
    wilaya_scope: str = "ALL"
    clearance_level: int = 2
    permissions: list[str] = Field(default_factory=list)


class StaffKYCQueueItem(BaseModel):
    session_id: str
    owner_user_id: str
    state: str
    applicant_ref: Optional[str] = None
    applicant_display: Optional[str] = None
    document_type: Optional[str] = None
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


class StaffOwnerProfile(BaseModel):
    user_id: str
    customer_number: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    status: str
    failed_biometric_logins: int = 0


class StaffKYCSessionDetail(StaffKYCQueueItem):
    document_metadata: Optional[dict[str, Any]] = None
    capture_metadata: Optional[dict[str, Any]] = None
    dossier_id: Optional[str] = None
    owner_profile: Optional[StaffOwnerProfile] = None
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


class StaffAgentItem(BaseModel):
    staff_id: str
    username: str
    role: str
    department: str
    wilaya_scope: str
    clearance_level: int
    permissions: list[str]
    active: bool
    created_at: datetime
    updated_at: datetime


class CreateStaffAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=8, max_length=128)
    role: StaffRole = "REVIEWER"
    department: StaffDepartment = "KYC_OPERATIONS"
    wilaya_scope: str = Field(default="ALL", min_length=1, max_length=128)
    clearance_level: Optional[int] = Field(default=None, ge=1, le=3)
    permissions: Optional[list[str]] = None


class CreateStaffAgentResponse(StaffAgentItem):
    totp_secret: str
    otpauth_uri: str


class UpdateStaffAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Optional[StaffRole] = None
    department: Optional[StaffDepartment] = None
    wilaya_scope: Optional[str] = Field(default=None, min_length=1, max_length=128)
    clearance_level: Optional[int] = Field(default=None, ge=1, le=3)
    permissions: Optional[list[str]] = None
    active: Optional[bool] = None


class StaffLoginTrackingItem(BaseModel):
    login_verification_id: str
    user_id: str
    customer_number: Optional[str] = None
    email: Optional[str] = None
    full_name: Optional[str] = None
    user_status: Optional[str] = None
    status: str
    attempts: int
    issued_at: datetime
    expires_at: datetime
    verified_at: Optional[datetime] = None
    result: Optional[dict[str, Any]] = None


class StaffTelemetrySummary(BaseModel):
    total_sessions: int
    manual_review_count: int
    approved_count: int
    rejected_count: int
    in_progress_count: int
    submitted_count: int
    total_logins_24h: int
    approved_logins_24h: int
    rejected_logins_24h: int
    locked_users_count: int
