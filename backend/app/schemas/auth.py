"""Authentication request and response schemas (DEC-020 + dev-login)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class DevLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str = Field(..., min_length=1, max_length=64)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
    customer_number: Optional[str] = None


class OnboardingTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    onboarding_id: str


class LoginChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    identifier: str = Field(..., min_length=2, max_length=255)


class LoginChallengeResponse(BaseModel):
    login_verification_id: str
    steps: list[Literal["LEFT", "RIGHT", "CENTER"]]
    issued_at: datetime
    expires_at: datetime
    max_video_bytes: int
    accepted_content_types: list[str]
    attempts_remaining: int


class LoginVideoUploadResponse(BaseModel):
    login_verification_id: str
    status: str
    media_sha256: str


class LoginVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login_verification_id: str = Field(..., min_length=1, max_length=64)


class UserProfileResponse(BaseModel):
    user_id: str
    customer_number: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    status: str
    kyc_badge: str = "APPROVED"
