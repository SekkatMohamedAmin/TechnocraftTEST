"""Authentication request and response schemas (development-only login)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class DevLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str = Field(..., min_length=1, max_length=64)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
