"""Environment-driven backend settings (no hardcoded secrets)."""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[3]
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(32)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "BEA Biometric KYC Backend"
    app_env: str = "development"
    database_url: str = "sqlite:///./bea_kyc.db"
    kyc_session_ttl_minutes: int = 30
    # Sessions held for a human reviewer are exempt from the onboarding TTL, but only for this long
    # (counted from the last session update); then they expire and their biometric data is purged.
    manual_review_retention_days: int = Field(default=7, ge=1, le=90)
    # Private, server-controlled temporary media storage (never served; files deleted after verification)
    biometric_storage_dir: Path = _REPO_ROOT / "backend" / "private_biometric_tmp"

    # Security & auth configuration (defaults safe for production; dev flags must be opted in)
    dev_auth_enabled: bool = False
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15

    # Controlled AI & fixture paths (fixtures disabled by default unless explicitly enabled)
    biometric_fixtures_enabled: bool = False
    fixtures_dir: Path = _REPO_ROOT / "data" / "synthetic"
    yunet_model_path: Path = _REPO_ROOT / "ai" / "models" / "face_detection_yunet_2023mar.onnx"
    sface_model_path: Path = _REPO_ROOT / "ai" / "models" / "face_recognition_sface_2021dec.onnx"
    max_fixture_bytes: int = 10 * 1024 * 1024  # 10 MB

    # Liveness policy (DEC-015). "strict_pad" (default, fail-closed) requires passive PAD PASS, which is
    # currently unavailable, so nothing auto-approves. "active_challenge" accepts a server-issued head-turn
    # challenge-response as WEAK liveness (NOT presentation-attack detection) for prototype demos only.
    liveness_policy: Literal["strict_pad", "active_challenge"] = "strict_pad"
    liveness_challenge_length: int = 5  # see DEC-015 replay guess-rate analysis
    liveness_challenge_ttl_seconds: int = 120
    liveness_max_attempts: int = 3
    max_liveness_video_bytes: int = 15 * 1024 * 1024  # 15 MB
    max_document_image_bytes: int = 8 * 1024 * 1024  # 8 MB (DEC-017)
    # OpenCV Zoo's published SFace cosine threshold. Vendor default, NOT calibrated on our population (KI-04).
    identity_match_threshold: float = 0.363
    # Decision engine (DEC-019); uncalibrated until the team dataset exists (KI-04).
    liveness_score_threshold: float = 0.5
    minimum_quality_score: float = 0.5
    # Passive anti-spoofing (MiniFASNet, DEC-018, demo licence). Missing weights -> fail closed.
    pad_enabled: bool = True
    pad_model_dir: Path = _REPO_ROOT / "ai" / "models"
    # Optional: route hard AI rejections (REJECTED) to MANUAL_REVIEW for human final say in Staff Portal.
    route_rejections_to_manual_review: bool = False

    # Simulated banking & payment policy (prototype only)
    supported_currency: str = "DZD"
    default_simulated_wallet_balance: str = "10000.00"
    payment_verification_max_age_minutes: int = 10
    # DEC-017: payments require a per-payment step-up (`pver_` id). The legacy KYC-session path
    # (DEC-014) is kept only for backward compatibility and is OFF by default.
    allow_kyc_session_payments: bool = False
    cors_allow_origins: list[str] = []

    # Transaction security pipeline (DEC-025): QR payments and user-to-user transfers.
    # HMAC key for bank-signed QR payloads. Required outside development/demo; in development a
    # random key is persisted in `biometric_storage_dir/.dev_qr_signing_key` so printed QRs survive restarts.
    qr_signing_key: str = ""
    personal_qr_ttl_minutes: int = Field(default=15, ge=1, le=1440)
    transaction_intent_ttl_seconds: int = Field(default=300, ge=60, le=1800)
    transaction_max_amount: str = "200000.00"
    daily_outgoing_limit: str = "300000.00"  # rolling 24 h, all outgoing transactions
    high_value_otp_threshold: str = "50000.00"  # at or above: OTP in addition to the face step-up
    max_outgoing_per_10_minutes: int = Field(default=10, ge=1)
    recipient_lookup_max_failures_per_hour: int = Field(default=10, ge=1)
    otp_ttl_seconds: int = Field(default=300, ge=60, le=900)
    otp_max_attempts: int = Field(default=3, ge=1, le=10)

    # Staff-visible biometric evidence (DEC-026): ID images and video frames kept encrypted (Fernet) for review.
    # Required outside development/demo; in development a key is persisted next to the private media.
    evidence_encryption_key: str = ""
    evidence_retention_days: int = Field(default=30, ge=1, le=365)

    model_config = SettingsConfigDict(
        env_prefix="BEA_",
        env_file=".env",
        extra="ignore",
    )

    # DEC-027: demo fallback for real-phone onboarding when the head-turn check fails. Off by default; refused
    # outside development/demo. KYC onboarding only (never login or payments); results are labelled DEMO_BYPASS.
    demo_liveness_bypass: bool = False

    @model_validator(mode="after")
    def _demo_bypass_only_in_dev_or_demo(self) -> "Settings":
        if self.demo_liveness_bypass and self.app_env.strip().lower() not in ("development", "demo"):
            raise ValueError("BEA_DEMO_LIVENESS_BYPASS is only permitted when BEA_APP_ENV is development or demo.")
        return self

    @model_validator(mode="after")
    def _active_challenge_only_in_dev_or_demo(self) -> "Settings":
        # DEC-015: active-challenge approval relies on fixture ID documents and weak liveness.
        if self.liveness_policy == "active_challenge" and self.app_env.strip().lower() not in ("development", "demo"):
            raise ValueError("BEA_LIVENESS_POLICY=active_challenge is only permitted when BEA_APP_ENV is development or demo.")
        return self

    def resolve_jwt_secret(self) -> str:
        """Return configured JWT secret, or ephemeral secret in dev-only mode."""
        if self.jwt_secret_key:
            return self.jwt_secret_key
        if self.app_env == "development" and self.dev_auth_enabled:
            return _EPHEMERAL_DEV_SECRET
        raise RuntimeError("BEA_JWT_SECRET_KEY must be configured outside development mode.")

    @property
    def dev_channels_enabled(self) -> bool:
        """Simulated delivery channels (e.g. returning a transaction OTP in the response) are dev/demo only."""
        return self.app_env.strip().lower() in ("development", "demo")

    def resolve_evidence_key(self) -> bytes:
        """Return the Fernet key for staff evidence: configured value, or a persisted dev-only key file."""
        if self.evidence_encryption_key:
            return self.evidence_encryption_key.encode("ascii")
        if not self.dev_channels_enabled:
            raise RuntimeError("BEA_EVIDENCE_ENCRYPTION_KEY must be configured outside development/demo.")
        from cryptography.fernet import Fernet

        key_file = Path(self.biometric_storage_dir) / ".dev_evidence_key"
        key_file.parent.mkdir(parents=True, exist_ok=True)
        if not key_file.exists():
            key_file.write_bytes(Fernet.generate_key())
        return key_file.read_bytes().strip()

    def resolve_qr_signing_key(self) -> bytes:
        """Return the QR HMAC key: configured value, or a persisted dev-only key file."""
        if self.qr_signing_key:
            if len(self.qr_signing_key) < 32:
                raise RuntimeError("BEA_QR_SIGNING_KEY must be at least 32 characters.")
            return self.qr_signing_key.encode("utf-8")
        if not self.dev_channels_enabled:
            raise RuntimeError("BEA_QR_SIGNING_KEY must be configured outside development/demo.")
        key_file = Path(self.biometric_storage_dir) / ".dev_qr_signing_key"
        key_file.parent.mkdir(parents=True, exist_ok=True)
        if not key_file.exists():
            key_file.write_text(secrets.token_hex(32), encoding="ascii")
        return key_file.read_text(encoding="ascii").strip().encode("ascii")


settings = Settings()
